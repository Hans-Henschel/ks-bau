"""W11 E3/E4: lokale Worker-Lage und Anleitung für die beiden Chat-Wecker.

CronSim 2.8: PyPI-Projektdokumentation, abgerufen 2026-11-16:
CronSim(expr, zonierte_zeit, reverse=True), next() liefert den vorigen Termin.
Kein Ersatzverfahren bei fehlendem Paket, kein Schreiben durch lage/anleitung.
"""
import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import worker_ablage as ablage
import worker_ideen
from worker_ablage import WorkerFehler

_SKRIPTE = Path(__file__).resolve().parent
if str(_SKRIPTE) not in sys.path:
    sys.path.insert(0, str(_SKRIPTE))
import wurzeln  # noqa: E402  (Werkstatt-Wurzel statt __file__-Ort)


def systemorte_gemeldet(env=None):
    """`wurzeln.systemorte()` samt Meldungen (Widerspruch, Leerwert) als Warnung auf stderr; die Meldungen
    selbst kommen aus `wurzeln` (Vertrag: sie werden nie verworfen)."""
    orte = wurzeln.systemorte(env=env)
    for meldung in orte.meldungen:
        sys.stderr.write("WARNUNG · Ort: %s\n" % meldung)
    return orte


ENV_AUFTRAG_ORT = "KS_AUFTRAG_ORT"


class WerkstattWurzelFehler(WorkerFehler, wurzeln.WurzelFehler):
    """Ortsfehler fuer neue Worker- und bestehende WurzelFehler-Faenger."""


def werkstatt_wurzel(env=None):
    """Auftrags-Ort der Worker (docs/worker/*) - EINE Regel fuer alle Worker-Skripte:
    `KS_AUFTRAG_ORT` > `REPO_ROOT` > Hauptordner aus `wurzeln.systemorte()` (Einstellung
    `KS_SYSTEM_ORT`, sonst Lage des Hauptordners). Kein Umschalten nach "liegt dort docs/worker?".
    Ist `KS_AUFTRAG_ORT` gesetzt, aber leer, relativ oder ohne docs/worker: Abbruch, kein Ausweichen;
    fuer die uebrigen Wege prueft `werkstatt_pruefen` laut."""
    env = os.environ if env is None else env
    if ENV_AUFTRAG_ORT in env:
        wert = env[ENV_AUFTRAG_ORT].strip()
        if not wert or not Path(wert).is_absolute() or not (Path(wert) / "docs" / "worker").is_dir():
            raise WorkerFehler("Werkstatt fehlt: %s=%r ist kein absoluter Ort mit docs/worker; es wird auf keinen "
                               "anderen ausgewichen" % (ENV_AUFTRAG_ORT, env[ENV_AUFTRAG_ORT]))
        return Path(wert)
    try:
        return _hauptordner_wahl(env)
    except wurzeln.WurzelFehler as exc:
        raise WerkstattWurzelFehler(str(exc)) from exc


def _hauptordner_wahl(env):
    ausdruecklich = (env.get("REPO_ROOT") or "").strip()
    if ausdruecklich:
        return Path(ausdruecklich)
    return Path(systemorte_gemeldet(env=env).hauptordner)


def wecker_hauptordner(env=None):
    """Hauptordner (`REPO_ROOT` > `wurzeln.systemorte()`), in `/`-Schreibweise; `KS_AUFTRAG_ORT` verschiebt
    ihn nicht. `worker_automationen.wecker_hauptordner` bildet denselben Wert."""
    return _hauptordner_wahl(os.environ if env is None else env).as_posix()


def _ist_klon(code_ort):
    try:
        return wurzeln.ist_werkzeug_klon(code_ort)
    except wurzeln.WurzelFehler as exc:
        raise WorkerFehler(str(exc)) from exc


def werkzeug_ort(code_ort, sonst, env=None, *, streng=True):
    """Werkzeug-Ort: das Repo des laufenden Skripts (`code_ort`), wenn es der ks-bau-Klon ist oder der
    Auftrags-Ort eigens eingestellt ist; sonst `sonst` (ein Repo fuer beides, Verhalten wie bisher).
    `streng` (der Pfad geht in Wecker-Texte bzw. wird nachgezogen): bei eingestelltem Auftrags-Ort zaehlt
    ausser der Kopie nur der Hauptordner; ein Ticket-Ordner oder anderer Ort bricht laut ab."""
    env = os.environ if env is None else env
    if _ist_klon(code_ort):
        return Path(code_ort)
    if ENV_AUFTRAG_ORT not in env:
        return Path(sonst)
    if streng:
        haupt = _hauptordner_wahl(env)
        if os.path.normcase(os.path.realpath(code_ort)) != os.path.normcase(os.path.realpath(haupt)):
            raise WorkerFehler("Werkzeug-Ort %s ist weder die Werkzeug-Kopie noch der Hauptordner %s; kein "
                               "Wecker-Text und kein Nachzug dorthin" % (code_ort, haupt))
    return Path(code_ort)


def auftrag_ort_statt(code_ort, env=None):
    """Arbeitsort eines Skripts, das bisher in seinem eigenen Repo (`code_ort`) arbeitete, dort aber den
    Auftrags-Ort meint (`gh`, Papiere, Ticket-Landungen)."""
    env = os.environ if env is None else env
    if ENV_AUFTRAG_ORT in env or _ist_klon(code_ort):
        return werkstatt_wurzel(env)
    return Path(code_ort)


def werkstatt_pruefen(root):
    """Laut abbrechen (Fehler mit Ort), wenn am gewaehlten Ort keine Werkstatt `docs/worker` liegt."""
    if not (Path(root) / "docs" / "worker").is_dir():
        raise WorkerFehler("Werkstatt fehlt: %s hat kein docs/worker (Ort: KS_AUFTRAG_ORT, REPO_ROOT, sonst "
                           "Hauptordner aus KS_SYSTEM_ORT bzw. Lage des Hauptordners)" % Path(root).as_posix())
    return Path(root)


def zeitplan_pfad(root=None):
    """`docs/worker/zeitplan.json` der Werkstatt-Wurzel (nicht des `__file__`-Orts)."""
    return werkstatt_pruefen(root or werkstatt_wurzel()) / "docs" / "worker" / "zeitplan.json"

# Quelle: Feld "zeitzone" in zeitplan.json (IANA-Name, stdlib zoneinfo; auf Windows braucht es das
# Paket tzdata). Dieser Wert gilt nur, wenn das Feld fehlt. Konsequenz: Cron und Anzeige folgen
# der Sommer-/Winterzeit; ein fester Versatz (datetime.now().astimezone()) tat das nicht.
ZEITZONE_STANDARD = "Europe/Berlin"
# 24 h: Fenster von `lage --kurz` für frühere Fehler. Quelle: Wache-Takt 1x je Tag (BOT-T4-Plan E2).
# Konsequenz: Ohne Wache über mehr als 24 h fallen ältere Fehler heraus, darum --fenster-h.
FENSTER_H = 24
# #3028 E2/Audit: genau diese Routinen liefern gruppierte Fälle an den Chef.
# Quelle: Plan, 541 offene fremde Fälle gemessen; Folge: keine fremde Fall-Flut.
# Innerhalb dieser Liste keine Obergrenze: sonst könnten ungelesene Fälle enden.
KURZ_FALL_ROUTINEN = frozenset({"runner", "schlange", "prueftermin"})


def cron_klasse():
    try:
        from cronsim import CronSim, CronSimError
    except ModuleNotFoundError as exc:
        if exc.name != "cronsim":
            raise
        raise WorkerFehler("Zeitplan · cronsim fehlt; python -m pip install -r requirements-worker.txt") from exc
    return CronSim, CronSimError


def soll_zeit(cron, jetzt, routine):
    klasse, fehler = cron_klasse()
    try:
        if len(cron.split()) != 5:
            raise WorkerFehler("Zeitplan · %s · Cron-Ausdruck ungültig (fünf Felder nötig)" % routine)
        return next(klasse(cron, jetzt, reverse=True))
    except (fehler, StopIteration) as exc:
        raise WorkerFehler("Zeitplan · %s · Cron-Ausdruck ungültig: %s" % (routine, exc)) from exc


def naechster_soll(cron, soll, routine):
    """Der Termin nach `soll` (vorwärts); begrenzt, welche Start-Marke zu welchem Termin gehört."""
    klasse, fehler = cron_klasse()
    try:
        return next(klasse(cron, soll))
    except (fehler, StopIteration) as exc:
        raise WorkerFehler("Zeitplan · %s · Cron-Ausdruck ungültig: %s" % (routine, exc)) from exc


def zeitplan_lesen(pfad=None, *, jetzt=None):
    """Vollständig prüfen, bevor auch nur eine Ergebniszeile ausgegeben wird.

    Schema: chats mit nullable ticket; aktiv ist optional, Standard true (E4).
    Alle anderen Felder sind Pflicht. Offene Ticketnummern sind kein Rateauftrag.
    """
    pfad = zeitplan_pfad() if pfad is None else pfad
    try:
        plan = json.loads(Path(pfad).read_text(encoding="utf-8"))
        if not isinstance(plan, dict):
            raise ValueError("Objekt erwartet")
        jetzt = lokale_zeit(jetzt, plan.get("zeitzone", ZEITZONE_STANDARD))
        for gruppe in ("system", "newsfeed"):
            ticket = plan["chats"][gruppe]["ticket"]
            if ticket is not None and (type(ticket) is not int or ticket <= 0):
                raise ValueError("Chat-Ticket muss positiv oder null (offen) sein")
        if type(plan["toleranz_min"]) is not int or plan["toleranz_min"] < 0:
            raise ValueError("toleranz_min muss eine nichtnegative Ganzzahl sein")
        frist = plan.get("lauf_frist_min")   # optional: ohne Feld keine Erkennung "gestartet, kein Ergebnis"
        if frist is not None and (type(frist) is not int or frist <= 0):
            raise ValueError("lauf_frist_min muss eine positive Ganzzahl sein")
        soll_zeit(plan["erneuern"], jetzt, "erneuern")
        namen = set()
        if not isinstance(plan["routinen"], list):
            raise ValueError("routinen muss eine Liste sein")
        for r in plan["routinen"]:
            if not isinstance(r["routine"], str) or not re.fullmatch(r"[a-z0-9_-]+", r["routine"]):
                raise ValueError("Routine-Name ungültig")
            if r["routine"] in namen:
                raise ValueError("Routine doppelt: " + r["routine"])
            namen.add(r["routine"])
            if r["gruppe"] not in ("system", "newsfeed"):
                raise ValueError("Gruppe ungültig: " + str(r["gruppe"]))
            if not isinstance(r["befehl"], str) or not r["befehl"].strip():
                raise ValueError("befehl fehlt")
            if type(r["lang"]) is not bool or type(r.get("aktiv", True)) is not bool:
                raise ValueError("lang/aktiv muss bool sein")
            date.fromisoformat(r["seit"])
            soll_zeit(r["cron"], jetzt, r["routine"])
        # #3028 W3-E12: `externe` ist optional, kein Wecker und keine Routine (kein Bot, kein Befehl).
        externe = plan.get("externe", [])
        if not isinstance(externe, list):
            raise ValueError("externe muss eine Liste sein")
        for e in externe:
            if not isinstance(e["name"], str) or not re.fullmatch(r"[a-z0-9_-]+", e["name"]):
                raise ValueError("Extern-Name ungültig")
            if e["name"] in namen:
                raise ValueError("Extern-Name doppelt oder wie eine Routine: " + e["name"])
            namen.add(e["name"])
            if not isinstance(e["workflow"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.ya?ml", e["workflow"]):
                raise ValueError("Extern-Workflow ungültig")
            if type(e["toleranz_min"]) is not int or e["toleranz_min"] < 0:
                raise ValueError("Extern toleranz_min muss eine nichtnegative Ganzzahl sein")
            if type(e.get("aktiv", True)) is not bool:
                raise ValueError("Extern aktiv muss bool sein")
            ZoneInfo(e["zone"])
            date.fromisoformat(e["seit"])
            soll_zeit(e["cron"], jetzt, e["name"])
        return plan
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ZoneInfoNotFoundError) as exc:
        raise WorkerFehler("Zeitplan · %s" % exc) from exc


def lokale_zeit(jetzt, zeitzone=ZEITZONE_STANDARD):
    if jetzt is None:
        try:
            return datetime.now(ZoneInfo(zeitzone))
        except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
            raise WorkerFehler("Zeitplan · Zeitzone %r unbekannt (tzdata installiert?): %s" % (zeitzone, exc)) from exc
    if jetzt.tzinfo is None or jetzt.utcoffset() is None:
        raise WorkerFehler("Zeitplan · jetzt braucht eine Zeitzone")
    return jetzt


def lokal(text, zone):
    wert = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if wert.tzinfo is None:
        raise WorkerFehler("Ablage · Zeit ohne Zeitzone")
    return wert.astimezone(zone)


def zeit_text(wert):
    return wert.strftime("%Y-%m-%d %H:%M")


def offene_chats(plan, gruppe):
    gruppen = (gruppe,) if gruppe is not None else ("system", "newsfeed")
    return ["OFFEN · Chat-Ticket %s ist noch nicht festgelegt." % g
            for g in gruppen if plan["chats"][g]["ticket"] is None]


def fehler_grund(name, body):
    # Starter- und Handeintrag-Köpfe stehen bereits im gespeicherten
    # Body; in der Tafel Routine und FEHLER genau einmal zeigen.
    grund = re.sub(r"^%s · Lauf \d{4}-\d{2}-\d{2} · FEHLER · " % re.escape(name), "", body)
    return grund.removeprefix("FEHLER · %s · " % name)


# Gruppe der Routine `runner` (zeitplan.json), die den Termin-Zustand der externen Einträge schreibt.
EXTERN_GRUPPE = "system"


def extern_zeile(e, zone):
    """Eine Zeile je externem Eintrag aus der Ablage: Zustand des jüngsten Termins, getrennt davon das letzte Artefakt-Urteil."""
    reihen = ablage.workflow_pruefung_lesen(e["workflow"])
    if not reihen:
        return "%s · extern · noch nie geprüft" % e["name"]
    neu = reihen[-1]
    urteil = [r for r in reihen if r["urteil"] is not None]
    letztes = ("letztes Artefakt-Urteil: Lauf %s · %s" % (urteil[-1]["lauf_id"], urteil[-1]["urteil"])
               if urteil else "noch kein Artefakt-Urteil")
    # „geprüft“ ist die Zeit der Zeile des jüngsten Termins, also des angezeigten Stands.
    return "%s · extern · Termin %d · %s · Lauf %s · %s · geprüft %s · gespeicherter Stand, nicht live" % (
        e["name"], neu["termin"], neu["zustand"], "–" if neu["lauf_id"] is None else neu["lauf_id"], letztes,
        zeit_text(lokal(neu["geprueft_utc"], zone)))


def lage_daten(plan, gruppe=None, jetzt=None, *, kurz=False, fenster_h=FENSTER_H):
    """SYS-COCKPIT-01 E4: ein Fachpfad für Text und JSON, nur lesend.

    `kurz`: Wächter-Fall-Inhalte (KURZ_FALL_ROUTINEN), sonst Zählzeilen, frühere Fehler (#3028).
    """
    jetzt = lokale_zeit(jetzt, plan.get("zeitzone", ZEITZONE_STANDARD))
    zone = jetzt.tzinfo
    daten = ablage.lage_lesen()
    laeufe = {l["routine"]: l for l in daten["laeufe"]}
    routinen = [r for r in plan["routinen"] if gruppe is None or r["gruppe"] == gruppe]
    namen = {r["routine"] for r in routinen}
    handlung, ausgeblieben, verspaetet_offen, laeuft, zeilen = [], [], [], [], []
    verspaetet_offen_termine = []
    marken = {}
    zugeordnet = {}  # R6-5: Marken mit `lauf_marke.lauf_id` (aus `lage_lesen`), gelten als erledigt
    zugeordnete_kennungen = set(daten.get("zugeordnet", ()))
    for m in daten.get("starts", []):  # fehlt nur bei fehlender Ablage-Datei (nichts gelaufen)
        marke_utc = lokal(m["gestartet"], zone).astimezone(timezone.utc)
        marken.setdefault(m["routine"], []).append(marke_utc)
        if m.get("kennung") in zugeordnete_kennungen:
            zugeordnet.setdefault(m["routine"], set()).add(marke_utc)
    fall_zahl = {}  # offene Fälle je Routine
    faelle, routinen_daten = [], []
    # #3028 E2: keine Obergrenze; neue Fälle dürfen nicht hinter alten verschwinden.
    for f in (sorted(daten["faelle"], key=lambda f: lokal(f["seit"], zone), reverse=True)
              if kurz else daten["faelle"]):
        if f["routine"] in namen:
            fall_zahl[f["routine"]] = fall_zahl.get(f["routine"], 0) + 1
            fall = json.loads(f["text"])
            faelle.append({"routine": f["routine"], "text": fall, "seit": f["seit"]})
            if kurz and f["routine"] not in KURZ_FALL_ROUTINEN:
                continue
            fall_text = " · ".join("%s: %s" % (k, v) for k, v in fall.items())
            handlung.append({"art": "fall", "text": "%s · %s · seit %s" % (
                f["routine"], fall_text, zeit_text(lokal(f["seit"], zone)))})
    frueher = {}
    if kurz:
        # Gelesen nach lage_lesen: ein dazwischen geschriebener Lauf zeigt einen Fehler höchstens doppelt.
        seit_fenster = jetzt.astimezone(timezone.utc) - timedelta(hours=fenster_h)
        for f in ablage.fruehere_fehler(seit_fenster):
            frueher.setdefault(f["routine"], []).append(f)
    for r in routinen:
        name = r["routine"]
        if kurz and name in fall_zahl and name not in KURZ_FALL_ROUTINEN:
            handlung.append({"art": "fall", "text": "%s · %d offene Fälle · Liste: worker_tafel.py lage" % (
                name, fall_zahl[name])})
        lauf = laeufe.get(name)  # Noch nie gelaufen ist ein eigener, sichtbarer Zustand.
        letzter = None
        einschraenkungen = []
        if lauf is not None:
            letzter = lokal(lauf["gestartet"], zone)
            if lauf["art"] == "bericht":
                einschraenkungen = ablage.eingeschraenkt_pruefen(json.loads(lauf["eingeschraenkt"]))
            if lauf["art"] == "fehler":
                handlung.append({"art": "fehler", "text": "%s · FEHLER · %s" % (name, fehler_grund(name, lauf["body"]))})
            elif lauf["handlung"] and name not in fall_zahl:
                handlung.append({"art": "bericht", "text": "%s · %s" % (name, re.sub(r"<!--.*?-->", "", lauf["body"], flags=re.S).strip())})
            for e in einschraenkungen:
                handlung.append({"art": "eingeschraenkt", "text": "%s · EINGESCHRÄNKT · %s: %s (%s)" % (
                    name, *[" ".join(e[k].split()) for k in ("quelle", "grund", "auswirkung")])})
        for f in frueher.get(name, []):
            # Ohne anderen Lauf der Routine (nur eine `abgelehnt`-Zeile) gibt es keinen juengsten Lauf zu nennen.
            juengster = ("kein anderer Lauf der Routine" if f["juengster_start"] is None else "jüngster Lauf: %s %s" % (
                f["juengste_art"], zeit_text(lokal(f["juengster_start"], zone))))
            handlung.append({"art": "frueherer_fehler", "text": "%s · FRÜHERER FEHLER · Lauf %s · %s · %s" % (
                name, zeit_text(lokal(f["gestartet"], zone)), fehler_grund(name, f["body"]), juengster)})
        if r.get("aktiv", True):
            # 120 min (W11, ⚠ BAUCH): 30 min Jitter + 90 min Spielraum.
            # Quelle/Konsequenz im Zeitplan; Ausfälle frühestens nach dieser Toleranz.
            grenze = (jetzt.astimezone(timezone.utc) - timedelta(minutes=plan["toleranz_min"])).astimezone(zone)
            soll = soll_zeit(r["cron"], grenze, name)
            seit = datetime.combine(date.fromisoformat(r["seit"]), time(), tzinfo=zone)
            if soll >= seit:
                # T5 (#1846): Erfüllt-Quelle ist die Start-Marke (Beginn des Laufs), weil die Ablage-Zeile
                # erst am Ende des Laufs entsteht. Wert: toleranz_min (zeitplan.json:4), kein neuer Wert.
                soll_utc = soll.astimezone(timezone.utc)
                fenster_ende = soll_utc + timedelta(minutes=plan["toleranz_min"])
                bis = naechster_soll(r["cron"], soll, name).astimezone(timezone.utc)
                eigene = sorted(t for t in marken.get(name, []) if soll_utc <= t < bis)
                # Eine Ablage-Zeile ersetzt die Marke nur bei Altläufen ohne Marke zu diesem Termin;
                # eine bekannte verspätete Marke bleibt auch nach Ende des Laufs "verspätet" (Audit E1).
                # Audit R2: die Ablage-Zeile des Folgetermins (>= bis) entschuldigt den alten Termin nicht,
                # sobald dazu Marken vorliegen (ein markierter Lauf gehört zu seinem eigenen Termin).
                letzter_utc = None if letzter is None else letzter.astimezone(timezone.utc)
                folge_marken = any(t >= bis for t in marken.get(name, []))
                abgelegt = ((not eigene) and letzter_utc is not None and letzter_utc >= soll_utc
                            and (letzter_utc < bis or not folge_marken))
                if any(t <= fenster_ende for t in eigene) or abgelegt:
                    pass   # pünktlich gestartet; Altlauf ohne Marke zählt über die Ablage-Zeile wie bisher
                elif eigene:
                    verspaetet_offen.append("%s · gestartet %s · fällig %s · kein Handlungsbedarf (App war evtl. zu)" % (
                        name, zeit_text(eigene[0].astimezone(zone)), zeit_text(soll)))
                    verspaetet_offen_termine.append({"routine": name, "faellig": soll_utc.isoformat()})
                else:
                    letzter_text = "noch nie gelaufen" if letzter is None else "letzter Lauf " + zeit_text(letzter)
                    ausgeblieben.append("%s · %s · fällig %s" % (name, letzter_text, zeit_text(soll)))
        frist = plan.get("lauf_frist_min")
        if frist is not None and marken.get(name):
            # T5 Absturz-Erkennung: jüngste Marke ohne danach beendete Ablage-Zeile. `beendet` statt
            # `gestartet`: der Starter schreibt `gestartet` vor der Marke, der Einzeiler setzt es auf die Endzeit.
            letzte_marke = max(marken[name])
            jetzt_utc = jetzt.astimezone(timezone.utc)
            fertig = (letzte_marke in zugeordnet.get(name, ())
                      or (lauf is not None and lokal(lauf["beendet"], zone).astimezone(timezone.utc) >= letzte_marke))
            alter = jetzt_utc - letzte_marke
            if not fertig and alter >= timedelta(0):
                marke_text = zeit_text(letzte_marke.astimezone(zone))
                if alter > timedelta(minutes=frist):
                    handlung.append({"art": "kein_ergebnis", "text": "%s · gestartet, kein Ergebnis · Start %s · seit %d min ohne Ablage-Zeile "
                                    "(Lauf-Frist %d min)" % (name, marke_text, alter.total_seconds() // 60, frist)})
                else:
                    laeuft.append("%s · läuft · Start %s (Lauf-Frist %d min)" % (name, marke_text, frist))
        if lauf is None:
            zeilen.append(name + " · noch nie gelaufen")
        else:
            zeilen.append("%s · letzter Lauf %s · %s · Exit %s" % (
                name, zeit_text(letzter), "eingeschränkt" if einschraenkungen else lauf["art"], lauf["exit_code"]))
        routinen_daten.append({"routine": name, "status": zeilen[-1],
                               "letzter_lauf": None if lauf is None else lauf["gestartet"],
                               "art": None if lauf is None else lauf["art"],
                               "exit": None if lauf is None else lauf["exit_code"],
                               "eingeschraenkt": bool(einschraenkungen)})
    # #3028 W3-E12: externe Einträge als gespeicherter Stand (Ablage `runner_workflow_pruefung`), nie live, nie GitHub.
    # Gruppe: die der Routine `runner` (system), die den Stand schreibt. Fälle/Ampel liest die Zeile nicht.
    if gruppe in (None, EXTERN_GRUPPE):
        for e in plan.get("externe", []):
            if not e.get("aktiv", True):
                continue
            zeilen.append(extern_zeile(e, zone))
            routinen_daten.append({"routine": e["name"], "status": zeilen[-1], "letzter_lauf": None,
                                   "art": "extern", "exit": None, "eingeschraenkt": False})
    # E4: Fälle/Berichte/Einschränkungen sind gelb, Fehler/fehlendes Ergebnis rot.
    ampel = "gruen"
    if handlung or ausgeblieben or verspaetet_offen:
        ampel = "gelb"
    if any(h["art"] in ("fehler", "kein_ergebnis") for h in handlung):
        ampel = "rot"
    return {"handlung": handlung, "ausgeblieben": ausgeblieben, "verspaetet_offen": verspaetet_offen,
            "verspaetet_offen_termine": verspaetet_offen_termine,
            "laeuft": laeuft, "zeilen": [] if kurz else zeilen, "fall_routinen": sorted(fall_zahl),
            "starts_tabelle": daten.get("starts_tabelle"),
            "gesamt_ampel": ampel, "routinen": routinen_daten, "faelle": faelle,
            "kurz": kurz, "fall_zahl": fall_zahl, "fruehere_fehler": frueher,
            "ideen_offen": len(ablage.vorschlaege_lesen("offen"))}


def lage_text(daten):
    handlung = [h["text"] for h in daten["handlung"]]
    ausgeblieben, verspaetet_offen, laeuft = (daten[k] for k in ("ausgeblieben", "verspaetet_offen", "laeuft"))
    fall_routinen, zeilen = daten["fall_routinen"], daten["zeilen"]
    aus = []
    if handlung:
        aus += ["HANDLUNGSBEDARF", *handlung]
        if fall_routinen and not daten["kurz"]:
            # Läufe schließen nie Fälle; nur dieser Befehl (Hans' Entscheid, Ticket #2668).
            aus.append("Fall bearbeitet? Schließen mit `python scripts/worker_tafel.py fall-erledigt ROUTINE --kennung K` "
                       "oder `--nr N --grund G [--detail D]` (Werte aus der Fall-Zeile oben).")
    if ausgeblieben:
        aus += ["AUSGEBLIEBEN", *ausgeblieben]
    if not handlung and not ausgeblieben:
        aus.append("Kein Handlungsbedarf, nichts ausgeblieben.")
    # W12 E4: eine Zeile, ausserhalb von HANDLUNGSBEDARF; nur wenn es etwas zu entscheiden gibt.
    ideen_offen = daten["ideen_offen"]
    if ideen_offen:
        aus.append("IDEEN-VORSCHLÄGE · %d offen · python scripts/worker_tafel.py ideen" % ideen_offen)
    if verspaetet_offen:
        aus += ["VERSPÄTET (NICHT BESTÄTIGT)", *verspaetet_offen]
    if laeuft:
        aus += ["LÄUFT", *laeuft]
    if daten["starts_tabelle"] is False:
        aus.append("HINWEIS · Start-Marken-Tabelle fehlt noch in der Ablage (entsteht beim nächsten Lauf mit "
                   "Start-Marke); bis dahin zählt nur die Ablage-Zeile, ein Langläufer kann fälschlich als ausgeblieben erscheinen.")
    return "\n".join([*aus, *zeilen,
                       "Rest-Risiko: Ist der Chat geschlossen, feuert nichts; die Lage wird erst beim Öffnen sichtbar."])


def lage(plan, *, gruppe=None, jetzt=None, kurz=False, fenster_h=FENSTER_H):
    return lage_text(lage_daten(plan, gruppe, jetzt, kurz=kurz, fenster_h=fenster_h))


def anleitung(plan, gruppe, *, erneuern=False):
    haupt = werkzeug_ort(_SKRIPTE.parent, wecker_hauptordner()).as_posix()
    tafel = 'python "%s/scripts/worker_tafel.py"' % haupt
    aus = offene_chats(plan, gruppe)
    aus.append("Erst CronList, nur Fehlendes anlegen; ausschließlich eigene KS-Worker:-Wecker dieses Chats verwalten.")
    if erneuern:
        aus.append("Erneuerung: die eigenen KS-Worker:-Wecker mit CronDelete löschen, danach aktive Wecker neu anlegen, einschließlich erneuern und tafel.")
    for r in plan["routinen"]:
        if r["gruppe"] != gruppe:
            continue
        if not r.get("aktiv", True):
            aus.append("Vorhandenen Wecker `KS-Worker:%s` löschen, nicht neu anlegen." % r["routine"])
            continue
        aus.append("CronCreate: Zeitplan `%s`, Text `KS-Worker:%s · %s`" % (
            r["cron"], r["routine"], r["befehl"].replace("<Hauptordner>", haupt)))
        if r["lang"]:
            aus.append("Beim Feuern von `KS-Worker:%s`: den Befehl als Hintergrund-Befehl starten "
                       "(Bash run_in_background), Ergebnis bei Benachrichtigung melden; keine Stoppuhr. "
                       "Diese Zeile gehört nicht in den Wecker-Text." % r["routine"])
    aus.append(f"Bearbeiteten Fall schließen: `{tafel} fall-erledigt ROUTINE --kennung K` oder `--nr N --grund G [--detail D]` "
               "(Werte aus der HANDLUNGSBEDARF-Zeile des Falls).")
    aus.append("CronCreate: Zeitplan `%s`, Text `KS-Worker:tafel · %s lage --gruppe %s`" % (plan["erneuern"], tafel, gruppe))
    aus.append("CronCreate: Zeitplan `%s`, Text `KS-Worker:erneuern · %s anleitung --gruppe %s --erneuern`" % (plan["erneuern"], tafel, gruppe))
    aus += ["Jetzt `%s lage --gruppe %s` ausführen." % (tafel, gruppe),
            "Ausgabe der Befehle wörtlich zeigen. Erste Zeilen FEHLER, EINGESCHRÄNKT und HANDLUNGSBEDARF nie zusammenfassen oder weglassen.",
            "Wecker laufen nach sieben Tagen ab. Erneuerung Montag/Mittwoch/Freitag 08:00: nach einem Ausfall höchstens fünf Tage Abstand; zwei Ausfälle nicht abgesichert.",
            "Kurzfristig aus: CronDelete (bis zur Erneuerung, höchstens drei Tage). Dauerhaft aus: aktiv=false im Zeitplan.",
            "Ist der Chat geschlossen oder beschäftigt, können Läufe ausbleiben; keine Nachholung geschlossener Zeiten. Beim Öffnen diese Anleitung erneut ausführen."]
    return "\n".join(aus)


def lauf_eintragen(routine, exit_code, text, *, jetzt=None, eingeschraenkt=None,
                   eingeschraenkt_datei=None, kennung=None):
    jetzt = lokale_zeit(jetzt)
    if kennung is None:
        # #5115 E4 (c): ohne --kennung gehoert das Ergebnis der juengsten offenen Hand-Marke dieser Routine.
        kennung = ablage.offene_hand_kennung(routine, jetzt)
    art = "bericht" if exit_code == 0 else "fehler"
    body = text
    if exit_code != 0:
        body = "FEHLER · %s · Exit %d · %s" % (routine, exit_code, text)
        if eingeschraenkt is not None or eingeschraenkt_datei is not None:
            body += " · Einschränkung verworfen (Fehler hat Vorrang)"
        eintraege = []
    else:
        try:
            if eingeschraenkt_datei is not None:
                pfad = Path(eingeschraenkt_datei)
                eingeschraenkt = pfad.read_text(encoding="utf-8") if pfad.exists() else None
            if isinstance(eingeschraenkt, str):
                eingeschraenkt = json.loads(eingeschraenkt)
            eintraege = ablage.eingeschraenkt_pruefen(eingeschraenkt)
        except (WorkerFehler, ValueError, OSError) as exc:
            body = "FEHLER · %s · ungültige Einschränkung: %s" % (routine, exc)
            ablage.lauf_schreiben(routine, "fehler", body, [], True,
                                 gestartet=jetzt, beendet=jetzt, exit_code=1, modell="ohne Starter",
                                 kennung=kennung)
            raise WorkerFehler(body) from exc
    # Handeintrag macht keine Fall-Aussage (None): Fälle bleiben unverändert.
    ablage.lauf_schreiben(routine, art, body, None if art == "bericht" else [], exit_code != 0,
                         gestartet=jetzt, beendet=jetzt, exit_code=exit_code, modell="ohne Starter",
                         eingeschraenkt=eintraege, kennung=kennung)
    return body


def _ideen_kurz(text):
    kurz = " ".join(str(text).split())
    if len(kurz) <= worker_ideen.KURZ_MAX:
        return kurz
    return kurz[:worker_ideen.KURZ_MAX - 1].rstrip() + "…"


def ideen():
    """W12 E4: bis zu zehn aelteste unentschiedene Vorschlaege (offen oder Annahme
    unterbrochen), laienlesbar, je mit Kurz-Zeile."""
    liste = sorted([*ablage.vorschlaege_lesen("offen"), *ablage.vorschlaege_lesen("in_annahme")],
                   key=lambda v: (str(v["lauf_datum"]), v["id"]))
    if not liste:
        return ("Keine Ideen-Vorschläge. Die Worker-Routinen legen selbst kein Ticket an; "
                "neue Vorschläge erscheinen hier nach ihrem Lauf.")
    zeilen = []
    for v in liste[:worker_ideen.ANZEIGE]:
        zeilen.append("%d · %s · %s" % (v["id"], v["routine"], v["titel"]))
        kurz = _ideen_kurz(v["text"])
        if v["status"] == "in_annahme":
            kurz += (" · Annahme unterbrochen: `idee-annehmen %d` prüft zuerst, ob das Ticket "
                     "schon auf GitHub steht" % v["id"])
        zeilen.append("    " + kurz)
    rest = len(liste) - worker_ideen.ANZEIGE
    if rest > 0:
        zeilen.append("… und %d weitere" % rest)
    zeilen.append("Annehmen: `python scripts/worker_tafel.py idee-annehmen <nr>` · "
                  "Ablehnen: `python scripts/worker_tafel.py idee-ablehnen <nr>` "
                  "(mehrere Nummern mit Leerzeichen).")
    return "\n".join(zeilen)


def start_eintragen(routine, *, jetzt=None, kennung=None):
    """T5: Start-Marke am Beginn eines Laufs (Routine, Startzeit, Lauf-Kennung).

    #5115 E4: `kennung` kommt vom ausfuehrenden Prozess (gekapselte Routinen); ohne sie ist es eine Hand-Marke und
    steht sofort als `lauf_marke(K, NULL, 'hand')`.
    """
    if not re.fullmatch(r"[a-z0-9_-]+", routine):
        raise WorkerFehler("start-eintragen: Routine-Name ungültig: %r" % routine)
    jetzt = lokale_zeit(jetzt)
    kennung = ablage.start_schreiben(routine, gestartet=jetzt, kennung=kennung,
                                     quelle=None if kennung else "hand")
    return "Start eingetragen · %s · %s · Kennung %s" % (routine, zeit_text(jetzt), kennung)


def fall_erledigt(routine, kennung=None, nr=None, grund=None, detail=None):
    if kennung is not None:
        if nr is not None or grund is not None or detail is not None:
            raise WorkerFehler("fall-erledigt: --kennung schließt --nr/--grund/--detail aus")
        fall = {"kennung": kennung}
    else:
        if nr is None or grund is None:
            raise WorkerFehler("fall-erledigt: --kennung oder --nr und --grund angeben")
        fall = {"nr": nr, "grund": grund}
        if detail is not None:
            fall["detail"] = detail
    ablage.fall_erledigt(routine, fall)
    felder = " · ".join(f"{k}: {v}" for k, v in fall.items())
    return f"Fall erledigt · {routine} · {felder}"


def fall_fix(test, commit):
    """W13 E5: Fix-Zeitpunkt eines Wackler-Tests setzen; nur Durchreichung an die Ablage."""
    sha, zeit = ablage.fall_fix(test, commit)
    return f"Fix gesetzt · {test} · Commit {sha} · {zeit}"


def positive_ganzzahl(text):
    try:
        wert = int(text)
    except ValueError:
        wert = 0
    if wert <= 0:
        raise argparse.ArgumentTypeError("ganze Zahl > 0 erwartet: %r" % text)
    return wert


def main(argv=None, *, zeitplan=None, jetzt=None, gh=None, sperre=None):
    parser = argparse.ArgumentParser(description=__doc__)
    unter = parser.add_subparsers(dest="befehl", required=True)
    l = unter.add_parser("lage")
    l.add_argument("--gruppe", choices=("system", "newsfeed"))
    l.add_argument("--kurz", action="store_true", help="Melde-Auszug mit früheren Fehlern")
    l.add_argument("--fenster-h", type=positive_ganzzahl,
                   help="nur mit --kurz: frühere Fehler der letzten N Stunden (Vorgabe %d)" % FENSTER_H)
    l.add_argument("--json", action="store_true", help="dieselbe Lage als JSON (nur lesend)")
    a = unter.add_parser("anleitung")
    a.add_argument("--gruppe", choices=("system", "newsfeed"), required=True)
    a.add_argument("--erneuern", action="store_true")
    e = unter.add_parser("lauf-eintragen")
    e.add_argument("routine")
    e.add_argument("--exit", dest="exit_code", type=int, required=True)
    e.add_argument("--text", default="Handeintrag ohne Berichtstext")  # optional nach E3
    optionen = e.add_mutually_exclusive_group()
    optionen.add_argument("--eingeschraenkt")
    optionen.add_argument("--eingeschraenkt-datei")
    e.add_argument("--kennung", help="Kennung der Start-Marke dieses Laufs (gekapselte Routinen)")
    st = unter.add_parser("start-eintragen")
    st.add_argument("routine")
    st.add_argument("--kennung", help="Kennung, die der ausfuehrende Prozess vor dem Start erzeugt hat")
    f = unter.add_parser("fall-erledigt")
    f.add_argument("routine")
    f.add_argument("--kennung")
    f.add_argument("--nr")
    f.add_argument("--grund")
    f.add_argument("--detail")
    fx = unter.add_parser("fall-fix", help="Fix-Zeitpunkt eines Wackler-Tests setzen (Nachmessung)")
    fx.add_argument("test")
    fx.add_argument("commit")
    unter.add_parser("ideen")
    an = unter.add_parser("idee-annehmen")
    an.add_argument("ids", nargs="+")
    ab = unter.add_parser("idee-ablehnen")
    ab.add_argument("ids", nargs="+")
    args = parser.parse_args(argv)
    if args.befehl == "lage" and args.fenster_h is not None and not args.kurz:
        l.error("--fenster-h gilt nur mit --kurz")
    try:
        if args.befehl == "ideen":
            print(ideen())
        elif args.befehl == "idee-annehmen":
            worker_ideen.annehmen(args.ids, gh=gh, sperre=sperre, ausgabe=print)
        elif args.befehl == "idee-ablehnen":
            for zeile in worker_ideen.ablehnen(args.ids):
                print(zeile)
        elif args.befehl == "fall-erledigt":
            print(fall_erledigt(args.routine, args.kennung, args.nr, args.grund, args.detail))
        elif args.befehl == "fall-fix":
            print(fall_fix(args.test, args.commit))
        elif args.befehl == "start-eintragen":
            print(start_eintragen(args.routine, jetzt=jetzt, kennung=args.kennung))
        elif args.befehl == "lauf-eintragen":
            print(lauf_eintragen(args.routine, args.exit_code, args.text, jetzt=jetzt,
                                eingeschraenkt=args.eingeschraenkt,
                                eingeschraenkt_datei=args.eingeschraenkt_datei, kennung=args.kennung))
        else:
            plan = zeitplan_lesen(zeitplan, jetzt=jetzt)
            if args.befehl == "lage":
                daten = lage_daten(plan, args.gruppe, jetzt, kurz=args.kurz,
                                   fenster_h=FENSTER_H if args.fenster_h is None else args.fenster_h)
                print(json.dumps(daten, ensure_ascii=False) if args.json else lage_text(daten))
            else:
                print(anleitung(plan, args.gruppe, erneuern=args.erneuern))
        return 0
    except (WorkerFehler, OSError, ValueError) as exc:
        print("FEHLER · %s" % exc)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
