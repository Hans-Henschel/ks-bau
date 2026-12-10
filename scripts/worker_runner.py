#!/usr/bin/env python3
"""#3028 Welle 1: Runner-Ausfälle und wartende Prüfläufe beobachten.

Nur GET bei GitHub, nur list/runs bei Orca; keine Tickets, kein Mergify-Schlüssel.
Der Starter speichert melden. Hier liegen nur Episoden und das quittierte Schließen.
--trocken/--nur-pruefen lesen auch die Ablage nur; Fehler liefern nie einen Teilbericht.
"""
import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import quote
from zoneinfo import ZoneInfo

import start_hilfe
import ticket_sitzung as ts
import worker_ablage as ablage
import worker_tafel as wt
from worker_ablage import WorkerFehler
from worker_automationen import _orca_liste, orca_lauf

REPO = "repos/{owner}/{repo}/"
# 600 s strikt überschreiten: d1 Hans' Wort „≈10 min“, d3 BAUCH daran angelehnt.
# Folge: genau 10 min meldet nicht, Übergänge unter 10 min bleiben ohne Fall.
SCHWELLE_S = 600
# 24 h: GitHub-Actions-Grenzen, Warteschlange eigener Runner (Plan R11, Abruf 2026-12-04).
# Folge: Abbruch nur nach created_at. Re-runs mit altem created_at sind eine
# bekannte Grenze (Plan/Audit: 0 von 2298 in 30 Tagen); updated_at steuert nicht.
FENSTER_H = 24
# 100: REST-Maximum (GitHub REST Actions, Abruf 2026-12-04); mehr Daten -> Folgeseite.
SEITENGROESSE = 100
# 20 Seiten: Plan R11, Messung rund 60 Läufe/h -> 14 Seiten/Tag + rund 40% Luft.
# Folge: nicht durchlaufenes Fenster nach 2000 Läufen ist FEHLER, nie Entwarnung.
MAX_SEITEN = 20
# 10 Wachläufe: W2d.8; Quelle Orca runs --help/Live-Schema 2026-12-04.
# Folge: ältere erfolgreiche Wache ggf. nicht sichtbar; Fall bleibt sicher offen.
WACHE_LIMIT = 10


def zeit(text):
    try:
        wert = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if wert.tzinfo is None or wert.utcoffset() is None:
            raise ValueError("Zeitzone fehlt")
        return wert.astimezone(timezone.utc)
    except (ValueError, TypeError, AttributeError) as exc:
        raise WorkerFehler("runner-lesefehler: Zeit nicht lesbar: %r" % text) from exc


def gh_standard(*args):
    """60 s: bestehendes GH_ZEITLIMIT, Plan; Fehler laut, kein Retry/Teilbericht."""
    programm = shutil.which("gh")
    if programm is None:
        raise WorkerFehler("runner-lesefehler: gh fehlt")
    try:
        p = subprocess.run([programm, *args], cwd=Path(__file__).resolve().parents[1],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=ts.GH_ZEITLIMIT,
                           **start_hilfe.verborgen_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkerFehler("runner-lesefehler: %s" % exc) from exc
    if p.returncode:
        raise WorkerFehler((p.stderr or p.stdout).strip())
    return p.stdout


class Leser:
    def __init__(self, gh, jetzt):
        self.gh, self.jetzt = gh, jetzt
        self.zaehler = {"github_aufrufe": 0, "seiten": {}, "reruns": 0, "rerun_felder": [],
                        "job_labels": []}

    def seite(self, pfad, feld, nummer, filter=None):
        """`filter`: optionale Abfrage-Paare (Liste aus (Name, Wert)); nur lesend, vom Aufrufer bestimmt."""
        self.zaehler["github_aufrufe"] += 1
        try:
            zusatz = "".join("&%s=%s" % (k, quote(v, safe="")) for k, v in (filter or ()))
            roh = self.gh("api", pfad + "?per_page=%d&page=%d%s" % (SEITENGROESSE, nummer, zusatz),
                          "--method", "GET")
            daten = json.loads(roh)
            teil, total = daten[feld], daten["total_count"]
            if (not isinstance(teil, list) or not all(isinstance(e, dict) for e in teil)
                    or type(total) is not int or total < 0):
                raise ValueError("Liste/total_count nicht lesbar")
            return teil, total
        except (WorkerFehler, SystemExit, OSError, subprocess.SubprocessError,
                ValueError, KeyError, TypeError) as exc:
            grund = "runner-api-abgelehnt" if feld == "runners" else "runner-lesefehler"
            raise WorkerFehler("%s: %s: %s" % (grund, pfad, exc)) from exc

    def liste(self, pfad, feld, *, fenster=False, filter=None, hoechstens=None):
        """`hoechstens`: ab dieser `total_count` (einschließlich) ist die Antwort unvollständig, laut statt abgeschnitten."""
        alle, vorige = [], None
        grenze = self.jetzt - timedelta(hours=FENSTER_H)
        nummer = 0
        while True:
            nummer += 1
            teil, total = self.seite(pfad, feld, nummer, filter)
            self.zaehler["seiten"][pfad] = nummer
            if hoechstens is not None and total >= hoechstens:
                raise WorkerFehler("runner-liste-unvollstaendig: %s: %d Treffer oder mehr (Grenze %d)"
                                   % (pfad, total, hoechstens))
            alt = False
            if fenster:
                # Annahme aus Plan: neueste created_at zuerst; bei Abweichung laut,
                # statt Episoden aufgrund einer falsch abgeschnittenen Liste zu beenden.
                for lauf in teil:
                    erstellt = zeit(lauf["created_at"])
                    zeit(lauf["updated_at"])
                    if vorige is not None and erstellt > vorige:
                        raise WorkerFehler("runner-liste-unvollstaendig: created_at nicht absteigend")
                    vorige = erstellt
                    if lauf.get("run_attempt", 1) > 1:
                        self.zaehler["reruns"] += 1
                        self.zaehler["rerun_felder"].append({k: lauf.get(k) for k in
                            ("id", "run_attempt", "created_at", "updated_at", "run_started_at", "status")})
                if teil:
                    # #3028 Audit/Router: Sortierung nach created_at, daher nur
                    # dieses Feld als Abbruch. updated_at ist ein Statuswechsel.
                    alt = zeit(teil[-1]["created_at"]) < grenze
            alle.extend(teil)
            if len(alle) >= total or alt:
                return alle
            if not teil or len(teil) < SEITENGROESSE:
                raise WorkerFehler("runner-liste-unvollstaendig: %s: %d von %d" % (pfad, len(alle), total))
            if fenster and nummer >= MAX_SEITEN:
                raise WorkerFehler("runner-liste-unvollstaendig: %s: 20 Seiten vor Fensterende" % pfad)


def labels(runner):
    werte = runner["labels"]
    if not isinstance(werte, list) or not all(isinstance(w, dict) and isinstance(w.get("name"), str) for w in werte):
        raise WorkerFehler("runner-api-abgelehnt: Labels unlesbar")
    return {w["name"].lower() for w in werte}


def beobachte(leser):
    repo_runner = leser.liste(REPO + "actions/runners", "runners")
    for r in repo_runner:
        labels(r)
        if not isinstance(r.get("status"), str) or type(r.get("busy")) is not bool:
            raise WorkerFehler("runner-api-abgelehnt: Zustand unlesbar")
    herz = [r for r in repo_runner if "ks-herzschlag" in labels(r)]
    laeufe = leser.liste(REPO + "actions/workflows/ks-herzschlag.yml/runs", "workflow_runs", fenster=True)
    queue = leser.liste(REPO + "actions/workflows/ks-tests-pc.yml/runs", "workflow_runs", fenster=True)
    bedingungen = {}
    if not herz or any(r["status"] != "online" for r in herz):
        text = ("nicht registriert" if not herz else "; ".join(
            "%s: %s, busy=%s" % (r["name"], r["status"], r["busy"]) for r in herz))
        bedingungen[(0, "herzschlag-runner-offline")] = {
            "text": "Herzschlag-Rechner: %s. Der Meldeweg über Orca und Chef-Bot hängt nicht am Runner." % text}
    wartend = []
    laufend = []
    for lauf in laeufe:
        status = lauf["status"]
        if not isinstance(status, str):
            raise WorkerFehler("runner-lesefehler: Laufstatus fehlt")
        if status == "queued":
            wartend.append((leser.jetzt - zeit(lauf["created_at"]), lauf))
        if status == "in_progress":
            seit = lauf["run_started_at"]
            laufend.append({"seit": seit, "minuten": (leser.jetzt - zeit(seit)).total_seconds() / 60,
                            "lauf_url": lauf["html_url"]})
    if wartend and max(a.total_seconds() for a, _ in wartend) > SCHWELLE_S:
        alter = max(a.total_seconds() for a, _ in wartend)
        bedingungen[(0, "herzschlag-stau")] = {
            "text": "%d Herzschlag-Läufe warten; ältester %.1f Minuten. Runner busy: %s. "
                    "Laufende Läufe seit: %s. Befund, keine Ursachenbehauptung." % (
                        len(wartend), alter / 60, [r["busy"] for r in herz], laufend),
            "wartende": len(wartend), "alter_s": alter, "laufend": laufend,
            "lauf_links": [r["html_url"] for _, r in wartend]}
    schlangen = [r for r in queue if r["status"] != "completed"
                 and (r["head_branch"] or "").startswith("mergify/merge-queue/")]
    # Org-Rechner nur nötig zur Negativ-Aussage „kein freier passender Rechner“;
    # fehlendes Recht ist dann FEHLER, nie „kein passender Rechner“.
    alle_runner = repo_runner
    org_gelesen = False
    for lauf in schlangen:
        jobs = leser.liste(REPO + "actions/runs/%s/jobs" % lauf["id"], "jobs")
        for job in jobs:
            if job["status"] != "queued":
                continue
            alter = (leser.jetzt - zeit(job["created_at"])).total_seconds()
            job_labels = job["labels"]
            if not isinstance(job_labels, list) or not job_labels or not all(isinstance(s, str) for s in job_labels):
                raise WorkerFehler("runner-lesefehler: Job-Labels unlesbar")
            leser.zaehler["job_labels"].append(job_labels)
            passend = [r for r in alle_runner if {s.lower() for s in job_labels} <= labels(r)]
            if alter <= SCHWELLE_S or any(r["status"] == "online" and not r["busy"] for r in passend):
                continue
            if not org_gelesen:
                org = leser.liste("orgs/{owner}/actions/runners", "runners")
                for r in org:
                    labels(r)
                    if not isinstance(r.get("status"), str) or type(r.get("busy")) is not bool:
                        raise WorkerFehler("runner-api-abgelehnt: Organisations-Zustand unlesbar")
                alle_runner = list({r["id"]: r for r in [*repo_runner, *org]}.values())
                org_gelesen = True
                passend = [r for r in alle_runner if {s.lower() for s in job_labels} <= labels(r)]
            if any(r["status"] == "online" and not r["busy"] for r in passend):
                continue
            prs = lauf["pull_requests"]
            if not prs or any(type(pr.get("number")) is not int or pr["number"] <= 0 for pr in prs):
                raise WorkerFehler("runner-lesefehler: Entwurfs-PR nicht lesbar")
            rechner = [{k: r[k] for k in ("name", "status", "busy")} for r in passend]
            for pr in prs:
                key = (pr["number"], "schlange-wartet-auf-runner")
                fall = {"text": "Entwurfs-PR #%s: Prüflauf wartet %.1f Minuten. Rechner: %s. Lauf: %s. "
                                "Befund, keine Deutung." % (pr["number"], alter / 60,
                                    rechner or "kein Rechner mit diesen Labels", lauf["html_url"]),
                        "alter_s": alter, "labels": job_labels, "rechner": rechner,
                        "lauf_url": lauf["html_url"]}
                # Ein Fall je PR/Episode; alle wartenden Jobs bleiben im Text sichtbar.
                if key in bedingungen:
                    bedingungen[key]["text"] += " " + fall["text"]
                else:
                    bedingungen[key] = fall
    return bedingungen


def episoden_lesen():
    if not Path(ablage.ablage_zustand.pfad("worker.sqlite")).exists():
        return []
    with ablage._verbindung() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='runner_episoden'").fetchone() is None:
            return []
        return [dict(r) for r in db.execute("SELECT * FROM runner_episoden ORDER BY beginn_utc")]


def art(nr, grund):
    return grund if nr == 0 else "%s:%d" % (grund, nr)


def wache_lesen(orca):
    automationen = _orca_liste(["automations", "list", "--json"], "automations", orca)
    treffer = [a for a in automationen if a.get("name") == "KS-Worker-chef-wache"]
    if len(treffer) != 1 or not treffer[0].get("id"):
        raise WorkerFehler("Chef-Wache nicht eindeutig lesbar")
    runs = _orca_liste(["automations", "runs", "--id", treffer[0]["id"],
                        "--limit", str(WACHE_LIMIT), "--json"], "runs", orca)
    zeiten = []
    for run in runs:
        if run["status"] == "completed":
            start = run["startedAt"]
            # Orca live: Unix-Millisekunden; ISO auch an der externen Systemgrenze lesbar.
            zeiten.append(datetime.fromtimestamp(start / 1000, timezone.utc)
                          if type(start) in (int, float) else zeit(start))
    return zeiten


# --- #3028 W3-E12: externer Eintrag (Mutations-Trend), eigener Teil neben beobachte() -----------------------
# 1000: GitHub liefert bei gefilterten Lauf-Suchen höchstens 1.000 Treffer (REST-Doku „List workflow runs for a
# workflow“, abgerufen 2026-12-09; Plan R26/R27). Schwelle `>=`, weil bei Kappung die wahre Zahl nicht erkennbar ist.
# Folge: ab 1.000 Treffern Lesefehler `mutation-trend-lesefehler`, nie stilles Abschneiden, keine Ausbleib-Bewertung.
MT_GRENZE = 1000
# Name des Mutations-Eintrags; Fall-Gründe heißen `<name>-ausgeblieben` usw. Quelle: Plan E12, Beispiele 37-47.
MT_NAME = "mutation-trend"
# Die Toleranz (720 min), `seit`, Cron und Zone stehen je Eintrag in docs/worker/zeitplan.json (`externe`, Quelle
# dort in `quellen.externe`): Soll-Termine werden erst ab Soll plus Toleranz bewertet (⚠ BAUCH, ein Datenpunkt).
# Zeitgrenze je GitHub-Aufruf: bestehende 60 s (`ts.GH_ZEITLIMIT` über `gh_standard`); Artefakt-Abruf 30 s im Leser.
ZUSTAENDE_VORLAEUFIG = ("läuft", "artefakt-fehler")


def externe_lesen(jetzt):
    """Aktive Einträge des Zeitplan-Abschnitts `externe`; Zeitplan-Fehler sind WorkerFehler (laut)."""
    plan = wt.zeitplan_lesen(jetzt=jetzt)
    return [e for e in plan.get("externe", []) if e.get("aktiv", True)]


def artefakt_standard(lauf_id):
    """Bestehender Leser der Cockpit-Kachel, nur lesend, an die Lauf-Id gebunden."""
    import cockpit_quellen
    return cockpit_quellen.mutation_trend(lauf_id=lauf_id)


def termin_nr(termin):
    return int(termin.astimezone(timezone.utc).strftime("%Y%m%d"))


def termine_bewertbar(eintrag, jetzt):
    """Alle Soll-Termine T mit seit <= T <= jetzt - Toleranz, aufsteigend, ohne Obergrenze (Plan R17)."""
    zone = ZoneInfo(eintrag["zone"])
    seit = datetime.combine(date.fromisoformat(eintrag["seit"]), time(), tzinfo=zone)
    grenze = jetzt - timedelta(minutes=eintrag["toleranz_min"])
    aus = []
    t = wt.naechster_soll(eintrag["cron"], seit - timedelta(minutes=1), eintrag["name"])
    while t <= grenze:
        aus.append(t)
        t = wt.naechster_soll(eintrag["cron"], t, eintrag["name"])
    return aus


def artefakt_urteil(daten, erstellt):
    """`mess_job_ausgefallen`, wenn eine Zeile job_ausgefallen mit datum nicht vor created_at des Laufs steht."""
    for ziel in daten["ziele"]:
        for e in ziel["eintraege"]:
            if e["status"] == "job_ausgefallen" and zeit(e["datum"]) >= erstellt:
                return "mess_job_ausgefallen"
    return "ok"


def mutation_eintrag(leser, eintrag, artefakt, erg):
    name, flow, cron = eintrag["name"], eintrag["workflow"], eintrag["cron"]
    alle = termine_bewertbar(eintrag, leser.jetzt)
    if not alle:
        return
    gespeichert = {z["termin"]: z for z in ablage.workflow_pruefung_lesen(flow)}

    def fenster_ende(t):
        return wt.naechster_soll(cron, t, name)

    def endgueltig(t):
        z = gespeichert.get(termin_nr(t))
        return (z is not None and leser.jetzt >= fenster_ende(t)
                and z["zustand"] not in ZUSTAENDE_VORLAEUFIG)

    offen = [t for t in alle if not endgueltig(t)]
    neu, grund_text, zugeordnet = {}, {}, {}
    if offen:
        # Abfrage-Fenster: ab dem Beginn des ältesten nicht endgültigen Termins, nicht ab `seit` (Plan R26).
        beginn = offen[0].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        laeufe = leser.liste(REPO + "actions/workflows/%s/runs" % flow, "workflow_runs",
                             filter=[("event", "schedule"), ("created", ">=" + beginn)], hoechstens=MT_GRENZE)
        for t in offen:
            nr, bis = termin_nr(t), fenster_ende(t)
            im_fenster = [(zeit(x["created_at"]), x) for x in laeufe if t <= zeit(x["created_at"]) < bis]
            if not im_fenster:
                neu[nr] = ("ausgeblieben", None, None)
                continue
            erstellt, lauf = max(im_fenster, key=lambda p: p[0])
            lid = lauf["id"]
            zugeordnet[nr] = (lid, lauf["created_at"])
            if lauf["status"] != "completed":
                neu[nr] = ("läuft", lid, None)
            elif lauf["conclusion"] != "success":
                neu[nr] = ("fehlgeschlagen", lid, None)
            else:
                alt = gespeichert.get(nr)
                if alt is not None and alt["lauf_id"] == lid and alt["urteil"] is not None:
                    urteil = alt["urteil"]          # je Lauf-Id genau ein Abruf
                else:
                    try:
                        urteil = artefakt_urteil(artefakt(lid), erstellt)
                    except (OSError, subprocess.SubprocessError, WorkerFehler, ValueError, KeyError, TypeError) as exc:
                        neu[nr] = ("artefakt-fehler", lid, None)
                        grund_text[nr] = str(exc)
                        continue
                neu[nr] = ("ok", lid, urteil) if urteil == "ok" else ("fehlgeschlagen", lid, urteil)
    zeilen = {nr: (z["zustand"], z["lauf_id"], z["urteil"]) for nr, z in gespeichert.items()}
    zeilen.update(neu)
    letzter_ok = max((nr for nr, z in zeilen.items() if z[0] == "ok" and nr in {termin_nr(t) for t in alle}),
                     default=None)
    for t in alle:
        nr = termin_nr(t)
        zustand, lid, urteil = zeilen[nr]
        soll = "Soll-Termin %s (UTC)" % t.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
        if lid is not None:
            erg["ende_zusatz"][nr] = "Zugeordnet: Lauf %s%s" % (
                lid, " (created_at %s)" % zugeordnet[nr][1] if nr in zugeordnet else "")
        if letzter_ok is not None and nr < letzter_ok:
            erg["ende_zusatz"][nr] = (erg["ende_zusatz"].get(nr, "Kein eigener Lauf") + "; erledigt durch späteren "
                                      "Erfolg: Termin %d, Lauf %s" % (letzter_ok, zeilen[letzter_ok][1]))
            continue            # Erledigung durch späteren Erfolg (R16 a): die Bedingungen entfallen
        if zustand == "ausgeblieben":
            erg["bedingungen"][(nr, name + "-ausgeblieben")] = {
                "text": "%s: %s ohne geplanten Lauf von %s (Toleranz %d min abgelaufen). Befund, keine Ursachenbehauptung." % (
                    name, soll, flow, eintrag["toleranz_min"])}
        elif zustand == "fehlgeschlagen" and urteil == "mess_job_ausgefallen":
            erg["bedingungen"][(nr, name + "-mess-job-ausgefallen")] = {
                "text": "%s: %s, Lauf %s war success, aber das Artefakt trägt job_ausgefallen (Mess-Job ausgefallen)." % (
                    name, soll, lid), "lauf_id": lid}
        elif zustand == "fehlgeschlagen":
            erg["bedingungen"][(nr, name + "-fehlgeschlagen")] = {
                "text": "%s: %s, Lauf %s endete nicht mit success (failure, cancelled oder timed_out)." % (name, soll, lid),
                "lauf_id": lid}
        elif zustand == "artefakt-fehler":
            erg["bedingungen"][(nr, name + "-artefakt-nicht-lesbar")] = {
                "text": "%s: %s, Lauf %s success, Artefakt nicht prüfbar: %s. Kein Urteil; nächster Takt versucht es erneut." % (
                    name, soll, lid, grund_text[nr]), "lauf_id": lid}
    for nr, (zustand, lid, urteil) in neu.items():
        erg["zeilen"].append((flow, nr, zustand, lid, urteil))


def mutation_beobachte(leser, externe, artefakt):
    """Eigener Teil nach beobachte(): ein Lesefehler hier ist nur der Fall `<name>-lesefehler`, nie ein Lauf-Abbruch."""
    erg = {"bedingungen": {}, "zeilen": [], "ende_zusatz": {}, "nicht_gelesen": set(), "warnungen": [],
           "praefixe": {MT_NAME}}
    aktuell = MT_NAME
    try:
        if externe is None:
            externe = externe_lesen(leser.jetzt)
        for eintrag in externe:
            aktuell = eintrag["name"]
            erg["praefixe"].add(aktuell)
            mutation_eintrag(leser, eintrag, artefakt or artefakt_standard, erg)
    except (WorkerFehler, KeyError, TypeError, ValueError) as exc:
        # Teilergebnisse verwerfen: Tabelle und offene Mutations-Episoden bleiben unberührt.
        grund = "%s: %s" % (type(exc).__name__, exc) if not isinstance(exc, WorkerFehler) else str(exc)
        erg.update(bedingungen={(0, aktuell + "-lesefehler"): {
            "text": "Mutations-Trend nicht lesbar: %s. Weder ausgeblieben noch ok beurteilbar." % grund}},
                   zeilen=[], ende_zusatz={}, nicht_gelesen={aktuell})
        erg["warnungen"].append({"hinweis": True, "text": "Mutations-Trend nicht lesbar: %s" % grund})
    return erg


def auswerten(*, gh=gh_standard, orca=orca_lauf, jetzt=None, nur_pruefen=False, externe=None, artefakt=None):
    jetzt = zeit(ablage.utc_text(jetzt or datetime.now(timezone.utc)))
    leser = Leser(gh, jetzt)
    bedingungen = beobachte(leser)  # Alle externen Messungen vor jedem lokalen Schreiben.
    mutation = mutation_beobachte(leser, externe, artefakt)
    bedingungen.update(mutation["bedingungen"])

    def geschuetzt(grund):
        # Nicht gelesener Mutations-Teil: seine offenen Episoden/Fälle sind nicht beurteilbar (außer dem Lesefehler selbst).
        return any(grund.startswith(n + "-") and grund != n + "-lesefehler" for n in mutation["nicht_gelesen"])

    episoden = episoden_lesen()
    zeilen = ablage.faelle_lesen("runner")
    bekannt = {tuple(json.loads(z["schluessel"])): z for z in zeilen}
    offen = [json.loads(z["text"]) for z in zeilen if z["offen"]]
    jetzt_text = ablage.utc_text(jetzt)
    for e in episoden:
        if (e["ende_utc"] is None and not any(art(*k) == e["art"] for k in bedingungen)
                and not geschuetzt(e["art"].partition(":")[0])):
            e["ende_utc"] = jetzt_text
    melden = []
    for (nr, grund), inhalt in bedingungen.items():
        episode = next((e for e in episoden if e["art"] == art(nr, grund) and e["ende_utc"] is None), None)
        if episode is None:
            episode = {"art": art(nr, grund), "beginn_utc": jetzt_text, "ende_utc": None}
            episoden.append(episode)
        fall = dict(nr=nr, grund=grund, detail=episode["beginn_utc"],
                    letzte_messung_utc=jetzt_text, **inhalt)
        key = ablage.fall_schluessel(fall)
        if key not in bekannt or bekannt[key]["offen"]:
            melden.append(fall)
    vorhanden = {ablage.fall_schluessel(f) for f in melden}
    erledigt, warnungen = [], list(mutation["warnungen"])
    wachen = []
    # Nur schon zuvor beendete Fälle dürfen jetzt geschlossen werden (zwei Stufen).
    if any(f.get("beendet") for f in offen):
        try:
            wachen = wache_lesen(orca)
        except (WorkerFehler, KeyError, ValueError, TypeError, OSError, OverflowError) as exc:
            warnungen.append({"hinweis": True, "text": "Chef-Wache nicht lesbar; beendet-aber-offen bleibt: %s" % exc})
    for fall in offen:
        key = ablage.fall_schluessel(fall)
        if key in vorhanden:
            continue
        if geschuetzt(fall["grund"]) and not fall.get("beendet"):
            continue    # nicht beurteilbar: bleibt unverändert offen, wird nicht als beendet gemeldet
        # #3028 Audit b: eine Wache zwischen Messung und Starter-Upsert hat
        # den Ende-Text noch nicht gesehen. Nur die Ablage liefert diese Marke.
        abgelegt = fall.get("beendet_abgelegt_utc") or bekannt[key]["abgelegt_utc"]
        if fall.get("beendet") and any(w > zeit(abgelegt) for w in wachen) and not nur_pruefen:
            erledigt.append(fall)
            continue
        if not fall.get("beendet"):
            episode = next((e for e in episoden if e["art"] == art(fall["nr"], fall["grund"])
                            and e["beginn_utc"] == fall["detail"]), None)
            ende = (episode or {}).get("ende_utc") or jetzt_text
            von = fall.get("letzte_messung_utc", fall["detail"])
            fall = dict(fall, beendet=ende, beendet_von=von,
                        text=fall["text"] + " beendet zwischen %s und %s (UTC)" % (von, ende)
                        + ("; %s" % mutation["ende_zusatz"][fall["nr"]]
                           if any(fall["grund"].startswith(n + "-") for n in mutation["praefixe"])
                           and fall["nr"] in mutation["ende_zusatz"] else ""))
        melden.append(fall)
    # Abbruch nach Episoden-Schreiben, aber vor dem Starter-Upsert: faelle bleibt
    # die Wahrheit über die Zustellung. Auch inzwischen beendete, nie abgelegte
    # Episoden werden nachgereicht; fehlende Einzelmesswerte werden nicht erfunden.
    for episode in episoden:
        if episode["ende_utc"] is None:
            continue
        grund, trenner, nummer = episode["art"].partition(":")
        nr = int(nummer) if trenner else 0
        fall = {"nr": nr, "grund": grund, "detail": episode["beginn_utc"],
                "beendet": episode["ende_utc"],
                "text": "%s%s seit %s, beendet %s. Einzelmessung vor Starter-Ablage unterbrochen; "
                        "keine Detailwerte nachträglich behauptet." % (
                            grund, (" (Soll-Termin %d)" if any(grund.startswith(n + "-") for n in mutation["praefixe"])
                                    else " (Entwurfs-PR #%d)") % nr if nr else "",
                            episode["beginn_utc"], episode["ende_utc"])}
        if ablage.fall_schluessel(fall) not in bekannt:
            melden.append(fall)
    if not nur_pruefen:
        # Episoden und alle quittierten Schließungen gemeinsam: ein WorkerFehler
        # rollt alles zurück, ein fehler-Lauf schließt somit keinen Fall.
        with ablage._verbindung(schreiben=True) as db:
            for e in episoden:
                db.execute("""INSERT INTO runner_episoden VALUES (?,?,?)
                    ON CONFLICT(art,beginn_utc) DO UPDATE SET ende_utc=excluded.ende_utc""",
                           (e["art"], e["beginn_utc"], e["ende_utc"]))
            for flow, nr, zustand, lid, urteil in mutation["zeilen"]:
                db.execute("""INSERT INTO runner_workflow_pruefung VALUES (?,?,?,?,?,?)
                    ON CONFLICT(workflow,termin) DO UPDATE SET zustand=excluded.zustand,
                    lauf_id=excluded.lauf_id, urteil=excluded.urteil, geprueft_utc=excluded.geprueft_utc""",
                           (flow, nr, zustand, lid, urteil, jetzt_text))
            for fall in erledigt:
                ablage.fall_erledigt("runner", fall, db=db)
    return {"melden": melden, "uebersprungen": [], "warnungen": warnungen,
            "zaehler": dict(gelesen=sum(leser.zaehler["seiten"].values()), **leser.zaehler)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--nur-pruefen", action="store_true")
    parser.add_argument("--trocken", action="store_true")
    args = parser.parse_args(argv)
    try:
        daten = auswerten(nur_pruefen=args.nur_pruefen or args.trocken)
    except (WorkerFehler, KeyError, TypeError, ValueError) as exc:
        print("FEHLER · runner · %s" % exc, file=sys.stderr)
        return 1
    print(json.dumps(daten, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
