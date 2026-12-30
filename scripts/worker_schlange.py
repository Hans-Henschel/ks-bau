#!/usr/bin/env python3
"""Worker-Routine `schlange` (SYS-WORKER-01 #3028, Welle 2, E1): die Merge-Schlange von Mergify beobachten.

Meldet (a) Austritte aus der Schlange ohne Merge (Ereignis `action.queue.leave`, `merged=false`), je Austritt genau
ein Fall; Tests, die bei mindestens zwei verschiedenen PRs in einer Kette scheitern, bilden eine Gruppe
(`gemeinsame-ursache`), (b) Stau nach Menge (S1: mehr als 5 PRs) und nach Zeit (S2: mehr als 60 Minuten ohne Merge
bei nicht leerer Schlange), (c) die Luecke `schlange-vollstaendigkeit-unbekannt` nach einer langen Pause.
Quelle der Schlange ist die Mergify-Schnittstelle (Hans-Entscheid 2026-12-02); GitHub nur fuer Laeufe, Logs, Rechner
und PR-Zustand. Schluessel nur aus der Umgebungsvariable MERGIFY_KEY, er erscheint in keiner Ausgabe.

Aufruf: python scripts/worker_schlange.py [--json] [--nur-pruefen|--trocken] [--fenster-ab ZEIT --fenster-bis ZEIT]
Das Skript liest nur (Mergify GET, `gh api` GET, git log, Ablage lesend, Orca lesend) und schreibt nichts: Faelle,
Marke und Schliessen legt der Starter atomar ab (Felder `melden`, `marke_bis`, `schliessen`). Mit `--nur-pruefen`
(schliesst `--trocken`, `--fenster-*` ein) bleibt `melden` auf den schon offenen Faellen, neue Faelle stehen nur als
Hinweiszeilen in `warnungen`; `marke_bis` und `schliessen` fehlen bzw. sind leer.
Exit 0 = Lauf durchgelaufen; Exit 1 nur bei Lauf-Fehler (`schluessel-fehlt`, `schluessel-abgelehnt`, `mergify-fehler`,
`gh-fehler`, `git-fehler`), ohne Wiederholung, ohne Ersatzweg, ohne Teilbericht.

Alle Aussenaufrufe sind einspritzbar (`transport`, `gh`, `git`, `wache`, `jetzt`); die Tests nutzen Fakes, kein Netz.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import start_hilfe
import worker_ablage as ablage
import worker_tafel
import worker_wackler as ww

UTC = datetime.timezone.utc
ROUTINE = "schlange"
REPO_VOLL = "Hans-Henschel/kalter-stern"
REPO_URL = "https://github.com/%s" % REPO_VOLL
GH_REPO = ww.REPO  # Ticket-Repo ausdruecklich (worker_wackler.REPO)
MERGIFY_BASIS = "https://api.mergify.com/v1/repos/%s/" % REPO_VOLL
ENTER = "action.queue.enter"
LEAVE = "action.queue.leave"

# --- Pipeline-Werte (Wert · Quelle · Konsequenz) ---------------------------------------------------------------
# Stau S1: mehr als 5 PRs. Quelle: Hans' Wort 2026-12-02 (Kommentar 7332833290). Folge: ab dem sechsten PR Meldung.
STAU_S1_MAX = 5
# Stau S2: mehr als 60 Minuten. Quelle: Hans' Wort 2026-12-02 (Kommentar 7332833290). Folge: Meldung ab 61 Minuten.
STAU_S2 = datetime.timedelta(minutes=60)
# Rueckblick 6 Stunden. Quelle: BAUCH, wie das Fenster (Plan W2 Schritt 2/3). Folge: darueber gilt der Beginn der
# nicht-leeren Schlange als 6 Stunden zurueck, der Stau also als erfuellt (der Fall-Beginn ist dann der erkennende Takt).
RUECKBLICK = datetime.timedelta(hours=6)
# Ueberlappung 30 Minuten. Quelle: BAUCH, ein Takt (Cron */30). Folge: ein ausgefallener oder verspaeteter Takt
# verliert keinen Austritt; Doppelmeldungen verhindert der Fall-Schluessel.
UEBERLAPP = datetime.timedelta(minutes=30)
# Normalfenster 6 Stunden 30 Minuten = Rueckblick plus Ueberlappung. Folge: ein Fensterbeginn davor ist ein
# Nachhol-Lauf (Fall `schlange-vollstaendigkeit-unbekannt`).
NORMALFENSTER = RUECKBLICK + UEBERLAPP
# Teilfenster 92 Tage. Quelle: E0 2026-12-09, `/logs` antwortet bei mehr als 93 Tagen Spanne mit 422, ein Tag Rand.
# Folge: lange Pausen bleiben kein Dauerfehler.
TEILFENSTER = datetime.timedelta(days=92)
# Kette 6 Stunden. Quelle: BAUCH, gemessen: die Austritte des 2.12. lagen innerhalb von 2 Stunden.
# Folge: zwei Austritte desselben Tests mit mehr als 6 Stunden Abstand sind zwei Einzelfaelle.
KETTE = datetime.timedelta(hours=6)
# Gruppenzeile hoechstens 300 Zeichen, Testname dann hoechstens 100. Quelle: Plan W2 Schritt 5 (f), Rechnung
# ERGEBNIS-Block 1500 Zeichen. Folge: nur eine zu lange Zeile wird gekuerzt ("… und k weitere (Details in lage)").
ZEILE_MAX = 300
NAME_MAX = 100
# Herkunft: bis 3 Commits zurueck nach `#<n>`. Quelle: BAUCH (2 von 2 gelesenen Commits trugen die Nummer).
HERKUNFT_COMMITS = 3
# Zuordnung Entwurfs-PR: Schliesszeit hoechstens 5 Minuten vor `received_at`. Quelle: BAUCH, gemessen 55 s.
# Folge: sonst "Lauf nicht zuordenbar" statt einer geratenen Zuordnung. Suche hoechstens 5 Seiten zu 100 PRs (BAUCH).
ENTWURF_FRIST = datetime.timedelta(minutes=5)
ENTWURF_SEITEN = 5
# Zeitgrenze je Mergify-Aufruf 60 s. Quelle: uebernommen von GH_ZEITLIMIT (ticket_sitzung), kein eigener Messwert.
# Folge: lauter Fehler `mergify-fehler`, keine Wiederholung.
MERGIFY_ZEITLIMIT = 60
# Seiten je Ereignis-Abfrage hoechstens 100 (100 Ereignisse je Seite). Quelle: BAUCH (E0: 1917 `enter` in 43 Tagen =
# 20 Seiten). Folge: darueber `mergify-fehler` statt Abschneiden.
LOG_SEITEN_MAX = 100
USER_AGENT = "ks-worker-schlange/1 (read-only)"   # Cloudflare blockt die Standard-Kennung von urllib (E0-Nachtrag R46)
KONFLIKT_CODES = ("CONFLICT_WITH_BASE_BRANCH", "CONFLICT_WITH_PULL_AHEAD")
ABGELAUFEN = ww.ABGELAUFEN
ZAHLWORT = {2: "zwei", 3: "drei", 4: "vier", 5: "fünf", 6: "sechs", 7: "sieben", 8: "acht", 9: "neun",
            10: "zehn", 11: "elf", 12: "zwölf"}


class SchlangeFehler(Exception):
    """Lauf-Fehler: das Skript endet laut mit Exit 1; `grund` ist der Fehler-Grund der FEHLER-Zeile."""

    def __init__(self, grund, text=""):
        super().__init__("%s: %s" % (grund, text) if text else grund)
        self.grund, self.text = grund, text


class MergifyFehler(SchlangeFehler):
    def __init__(self, status, code, text, aufbewahrung=False):
        super().__init__("mergify-fehler", "HTTP %s%s: %s" % (status, " error_code %s" % code if code else "", text))
        self.status, self.code, self.aufbewahrung = status, code, aufbewahrung


# --- Zeit -------------------------------------------------------------------------------------------------------
def dt(wert):
    if isinstance(wert, datetime.datetime):
        d = wert
    else:
        try:
            d = datetime.datetime.fromisoformat(str(wert).replace("Z", "+00:00"))
        except ValueError:
            raise SchlangeFehler("mergify-fehler", "Zeit nicht lesbar: %r" % (str(wert)[:40],)) from None
    if d.tzinfo is None:
        raise SchlangeFehler("mergify-fehler", "Zeit ohne Zeitzone: %r" % (str(wert)[:40],))
    return d.astimezone(UTC)


def zt(d):
    return dt(d).strftime("%Y-%m-%dT%H:%M:%SZ")


def hhmm(d):
    return dt(d).strftime("%H:%M")


# --- Mergify ----------------------------------------------------------------------------------------------------
def transport_standard(url, kopf, zeit):
    """(Status, Kopfzeilen, Text); HTTP-Fehler sind eine Antwort, alles andere eine Ausnahme."""
    anfrage = urllib.request.Request(url, headers=kopf)  # noqa: S310 - Mergify-API-Endpunkt aus eigener Konfiguration
    try:
        with urllib.request.urlopen(anfrage, timeout=zeit) as r:  # noqa: S310 - Mergify-API-Endpunkt aus eigener Konfiguration
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode("utf-8", "replace")


def _fehlercode(text):
    """Mergify-Fehlercode (Text wie APPLICATION_KEY_EXPIRED) oder eine Zahl (Cloudflare 1010) oder None."""
    m = re.search(r"APPLICATION_KEY_[A-Z_]+", text)
    if m:
        return m.group(0)
    try:
        daten = json.loads(text)
    except ValueError:
        return None
    for schluessel in ("error_code", "code"):
        wert = daten.get(schluessel) if isinstance(daten, dict) else None
        if wert is None and isinstance(daten, dict) and isinstance(daten.get("detail"), dict):
            wert = daten["detail"].get(schluessel)
        if wert is not None:
            return str(wert)
    return None


class Mergify:
    def __init__(self, transport, key):
        self.transport, self.key, self.aufrufe = transport, key, 0

    def rein(self, text):
        """Kein Schluessel in Fehlertexten."""
        text = str(text)
        if self.key:
            text = text.replace(self.key, "***")
        return re.sub(r"(?i)bearer\s+\S+", "Bearer ***", text)

    def get(self, pfad, params=()):
        url = MERGIFY_BASIS + pfad + ("?" + urllib.parse.urlencode(list(params)) if params else "")
        kopf = {"Authorization": "Bearer " + self.key, "Accept": "application/json", "User-Agent": USER_AGENT}
        self.aufrufe += 1
        try:
            status, headers, text = self.transport(url, kopf, MERGIFY_ZEITLIMIT)
        except Exception as exc:    # Systemgrenze: Netz, Zeitgrenze, Zertifikat
            raise MergifyFehler(None, None, "keine Antwort (%s)" % self.rein(exc)[:200]) from None
        headers = {str(k).lower(): v for k, v in (headers or {}).items()}
        if status != 200:
            code = _fehlercode(text)
            if status in (401, 403) and code and not code.isdigit():
                raise SchlangeFehler("schluessel-abgelehnt", "HTTP %s %s" % (status, self.rein(code)))
            aufbewahrung = (status in ABGELAUFEN or (status == 422 and re.search(
                r"retention|retained|too old|no longer available", text, re.I) is not None))
            raise MergifyFehler(status, code and self.rein(code), self.rein(text)[:200], aufbewahrung)
        try:
            return json.loads(text), headers
        except ValueError:
            raise MergifyFehler(status, None, "Antwort ist kein JSON") from None

    def events(self, typen, ab, bis):
        """Alle Ereignisse der Typen im Fenster; `event_type` wiederholt (kommagetrennt gaebe 422, E0-Nachtrag R46)."""
        basis = [("event_type", t) for t in typen] + [("received_from", zt(ab)), ("received_to", zt(bis)),
                                                      ("per_page", "100")]
        alle, cursor, gesehen = [], None, set()
        for _ in range(LOG_SEITEN_MAX):
            daten, headers = self.get("logs", basis + ([("cursor", cursor)] if cursor else []))
            if not isinstance(daten, dict) or not isinstance(daten.get("events"), list):
                raise MergifyFehler(200, None, "Antwort von /logs ohne Liste `events`")
            alle += [e for e in daten["events"] if isinstance(e, dict)]
            m = re.search(r'<([^>]*)>\s*;\s*rel="?next"?', headers.get("link", ""))
            cursor = (urllib.parse.parse_qs(urllib.parse.urlsplit(m.group(1)).query).get("cursor") or [None])[0] \
                if m else None
            if not cursor:
                return alle
            if cursor in gesehen:
                raise MergifyFehler(200, None, "Seitenfolge dreht sich im Kreis")
            gesehen.add(cursor)
        raise MergifyFehler(200, None, "mehr als %d Seiten /logs" % LOG_SEITEN_MAX)


def _nummer(eintrag):
    if isinstance(eintrag, dict):
        eintrag = eintrag.get("number")
    return eintrag if isinstance(eintrag, int) else None


def queue_mitglieder(status):
    """{PR: {queued_at, batch_start}}: verschiedene PR-Nummern ueber Batches, `forming_batches` und Wartende (Menge,
    nicht Summe: die PRs eines sich bildenden Batches stehen auch bei den Wartenden). Entwurfs-PRs
    (`queue_pull_request_number`, `mergify/merge-queue/<hash>`) sind nie Mitglied."""
    if not isinstance(status, dict):
        raise MergifyFehler(200, None, "Status der Schlange ist kein Objekt")
    if not all(isinstance(status.get(k), list) for k in ("batches", "waiting_pull_requests")):
        raise MergifyFehler(200, None, "Status der Schlange ohne Listen `batches`/`waiting_pull_requests`")
    mitglieder = {}
    for liste in (status.get("batches"), status.get("forming_batches")):
        for batch in liste if isinstance(liste, list) else []:
            for pr in (batch.get("pull_requests") or []) if isinstance(batch, dict) else []:
                nr = _nummer(pr)
                if nr is not None:
                    mitglieder.setdefault(nr, {})["batch_start"] = batch.get("started_at")
    for pr in status.get("waiting_pull_requests") or []:
        nr = _nummer(pr)
        if nr is not None:
            mitglieder.setdefault(nr, {})["queued_at"] = pr.get("queued_at") if isinstance(pr, dict) else None
    return mitglieder


# --- Rechnen: Intervalle, Ketten, Texte -----------------------------------------------------------------------
def rt(ereignis):
    return dt(ereignis.get("received_at"))


def einreihzeit(ereignis):
    """Beginn eines PR in der Schlange = `metadata.queued_at` des `enter` (nicht `received_at`, ~16 s spaeter)."""
    wert = (ereignis.get("metadata") or {}).get("queued_at")
    return dt(wert) if wert else rt(ereignis)


def intervalle(events, mitglieder, since, jetzt, warnungen=None):
    """Zeitraeume je PR in der Schlange aus `enter`/`leave`; Beginn vor `since` gilt als `since` (Deckel); ein offener
    Zeitraum eines Mitglieds endet jetzt. Fehlt fuer ein Mitglied jeder Beleg, ist der Beginn der Takt plus Hinweis."""
    je_pr, iv, offen = defaultdict(list), [], set()
    for e in events:
        if isinstance(e.get("pull_request"), int):
            je_pr[e["pull_request"]].append(e)
    for pr, liste in je_pr.items():
        start = None
        for e in sorted(liste, key=rt):
            if e.get("type") == ENTER:
                start = max(einreihzeit(e), since)
            elif e.get("type") == LEAVE:
                iv.append((start if start is not None else since, rt(e)))
                start = None
        if start is not None and pr in mitglieder:
            iv.append((start, jetzt))
            offen.add(pr)
    for pr, info in mitglieder.items():
        if pr in offen:
            continue
        beleg = info.get("queued_at") or info.get("batch_start")
        if beleg:
            iv.append((max(dt(beleg), since), jetzt))
        else:
            iv.append((jetzt, jetzt))
            if warnungen is not None:
                warnungen.append({"hinweis": True, "text": "Beginn von #%d in der Schlange unbekannt, "
                                  "gilt als dieser Takt (kein Stau aus Unwissen)" % pr})
    return iv


def vereinigen(iv):
    segmente = []
    for s, e in sorted(iv):
        if segmente and s <= segmente[-1][1]:
            segmente[-1][1] = max(segmente[-1][1], e)
        else:
            segmente.append([s, e])
    return segmente


def s2_bewerten(events, mitglieder, since, jetzt, warnungen):
    events = [e for e in events if since <= rt(e) <= jetzt]
    letzter = max((rt(e) for e in events if e.get("type") == LEAVE and (e.get("metadata") or {}).get("merged") is True),
                  default=None)
    segmente = vereinigen(intervalle(events, mitglieder, since, jetzt, warnungen))
    offene = [s for s in segmente if s[1] >= jetzt]
    beginn = offene[0][0] if offene else jetzt
    ablauf = max(letzter, beginn) if letzter else beginn
    deckel = beginn <= since and ablauf == beginn
    return {"erfuellt": (jetzt - ablauf) > STAU_S2, "beginn": jetzt if deckel else ablauf, "ablauf": ablauf,
            "minuten": int((jetzt - ablauf).total_seconds() // 60)}


def s2_ende(events, mitglieder, beginn, jetzt, laenge):
    """Erster Merge nach dem Beginn oder erste Leerung der Schlange seit dem Beginn; None = noch nicht beendet."""
    events = [e for e in events if beginn < rt(e) <= jetzt]
    merges = [rt(e) for e in events if e.get("type") == LEAVE and (e.get("metadata") or {}).get("merged") is True]
    segmente = vereinigen(intervalle(events, mitglieder, beginn, jetzt))
    leere = next((s[1] for s in segmente if s[1] < jetzt), None)
    if leere is None and laenge == 0:
        leere = max((s[1] for s in segmente), default=jetzt)
    kandidaten = merges + ([leere] if leere else [])
    return min(kandidaten) if kandidaten else None


def ketten_bilden(mitglieder):
    """Ketten je Test: nach Zeit sortiert, Bruch bei mehr als KETTE Abstand; Gruppe = mindestens zwei verschiedene PRs."""
    je_test, ketten = defaultdict(list), []
    for m in mitglieder:
        for t in m["tests"]:
            je_test[t].append(m)
    for test, ms in je_test.items():
        ms.sort(key=lambda m: (m["zeit"], m["kennung"]))
        akt = []
        for m in ms:
            if akt and m["zeit"] - akt[-1]["zeit"] > KETTE:
                ketten.append(_kette(test, akt))
                akt = []
            akt.append(m)
        ketten.append(_kette(test, akt))
    return [k for k in ketten if len(k["prs"]) >= 2]


def _kette(test, ms):
    return {"id": "%s|%s" % (test, ms[0]["austritt"]), "test": test, "mitglieder": ms,
            "prs": sorted({m["nr"] for m in ms}), "ab": ms[0]["zeit"], "bis": ms[-1]["zeit"]}


def zahl_prs(n):
    return "%s PRs" % ZAHLWORT.get(n, n)


def rechner_je_pr(kette):
    """Je PR nur die Rechner, auf denen genau der Test dieser Kette scheiterte."""
    je = defaultdict(set)
    for m in kette["mitglieder"]:
        je[m["nr"]].update(m["runner_je_test"].get(kette["test"], []))
    return {pr: sorted(v) for pr, v in je.items()}


def rechner_satz(kette):
    alle = sorted({r for v in rechner_je_pr(kette).values() for r in v})
    if not alle:
        return "Rechner unbekannt"
    if len(alle) == 1:
        return "alle auf Rechner %s" % alle[0]
    return "auf mehreren Rechnern (%s) — main oder Umgebung aller Rechner" % ", ".join(alle)


def kurze_zeile(test, listen, vorlage, knapp=None):
    """Zeile mit allen PR-Nummern; nur wenn die fertige Zeile ZEILE_MAX ueberschreitet, kuerzt sie Testname und
    PR-Listen (die laengste zuerst). `knapp` ersetzt dann die Vorlage, falls sie den Testnamen wiederholt."""
    def bauen(vorl, name, behalten):
        texte = []
        for prs, k in zip(listen, behalten):
            teile = ["#%d" % p for p in prs[:k]]
            if k < len(prs):
                teile.append("… und %d weitere (Details in lage)" % (len(prs) - k))
            texte.append(", ".join(teile))
        return vorl(name, *texte)

    behalten = [len(prs) for prs in listen]
    zeile = bauen(vorlage, test, behalten)
    if len(zeile) <= ZEILE_MAX:
        return zeile
    test = test if len(test) <= NAME_MAX else test[:NAME_MAX - 1] + "…"
    zeile = bauen(knapp or vorlage, test, behalten)
    while len(zeile) > ZEILE_MAX and any(behalten):
        behalten[behalten.index(max(behalten))] -= 1
        zeile = bauen(knapp or vorlage, test, behalten)
    return zeile[:ZEILE_MAX]


def meldungstext(kette, neu_mitglieder, alte_prs, ticket):
    """Eine Zeile je Kette und Lauf: Gruppe bildet sich, Nachtrag +PR oder erneuter Austritt."""
    ab, test = hhmm(kette["ab"]), kette["test"]
    herkunft = "Herkunft Ticket #%d" % ticket if ticket else "Herkunft unbekannt"
    neue_prs = sorted({m["nr"] for m in neu_mitglieder})
    if len(alte_prs) < 2:
        return kurze_zeile(test, [kette["prs"]], lambda t, liste: "Gruppe aus %s zu %s (ab %s UTC): %s; %s; %s" % (
            zahl_prs(len(kette["prs"])), t, ab, liste, rechner_satz(kette), herkunft))
    zusatz = [p for p in neue_prs if p not in alte_prs]
    erneut = [p for p in neue_prs if p in alte_prs]

    def nachtrag(t, liste):
        return "Nachtrag +PR %s zur Gruppe %s (ab %s UTC)" % (liste, t, ab)

    def wieder(t, liste):
        return "%s erneut (%s)" % (liste, t)

    if not erneut:
        return kurze_zeile(test, [zusatz], lambda t, a: "%s; %s" % (nachtrag(t, a), herkunft))
    if not zusatz:
        return kurze_zeile(test, [erneut], lambda t, b: "%s; %s" % (wieder(t, b), herkunft))
    # verbunden und zu lang: der Testname steht nur einmal, sonst passen zwei Kuerzungen nicht in die Zeile
    return kurze_zeile(test, [zusatz, erneut],
                       lambda t, a, b: "%s; %s; %s" % (nachtrag(t, a), wieder(t, b), herkunft),
                       knapp=lambda t, a, b: "%s; %s erneut; %s" % (nachtrag(t, a), b, herkunft))


def ticket_aus_zweig(ref):
    m = re.match(r"ticket/(\d+)-", ref or "")
    return int(m.group(1)) if m else None


# --- Lauf-Kontext -----------------------------------------------------------------------------------------------
class Lauf:
    def __init__(self, mergify, gh, git, wache, jetzt, nur_pruefen=False, fenster_ab=None, fenster_bis=None):
        self.mergify, self._gh, self._git, self.wache = mergify, gh, git, wache
        self.jetzt, self.nur_pruefen = jetzt, nur_pruefen
        self.fenster_ab, self.fenster_bis = fenster_ab, fenster_bis
        self.warnungen, self.gh_aufrufe = [], 0
        self._prs, self._herkunft = {}, {}

    # GitHub ------------------------------------------------------------------------------------------------
    def gh_text(self, pfad, abgelaufen_ok=False):
        self.gh_aufrufe += 1
        try:
            return self._gh("api", GH_REPO + pfad)
        except ww.GhFehler as exc:
            if abgelaufen_ok and exc.status in ABGELAUFEN:
                return None
            raise SchlangeFehler("gh-fehler", str(exc.text)[:300]) from None

    def gh_json(self, pfad, abgelaufen_ok=False):
        text = self.gh_text(pfad, abgelaufen_ok)
        if text is None:
            return None
        try:
            return json.loads(text)
        except ValueError:
            raise SchlangeFehler("gh-fehler", "Antwort zu %s ist kein JSON" % pfad) from None

    def pr_info(self, nr):
        if nr not in self._prs:
            d = self.gh_json("pulls/%d" % nr)
            if not isinstance(d, dict):
                raise SchlangeFehler("gh-fehler", "PR %d: Antwort unlesbar" % nr)
            # offen: True/False nur mit Beleg (`merged` oder gueltiges `state`), sonst None = Lesefehler
            if d.get("merged") is True:
                offen = False
            elif d.get("state") in ("open", "closed"):
                offen = d["state"] == "open"
            else:
                offen = None
            self._prs[nr] = {"offen": offen, "ref": (d.get("head") or {}).get("ref")}
        return self._prs[nr]

    def jobs(self, lauf_id):
        alle, seite = [], 1
        while True:
            d = self.gh_json("actions/runs/%d/jobs?per_page=100&page=%d" % (lauf_id, seite), abgelaufen_ok=True)
            if d is None:
                return None
            teil = d.get("jobs") or []
            alle += teil
            if len(alle) >= (d.get("total_count") or 0) or len(teil) < 100:
                return alle
            seite += 1

    def entwurf_lauf(self, ereignis):
        """Fallback ohne Lauf-Link im Ereignis: geschlossener Entwurfs-PR `merge queue: checking #<nr> …`."""
        nr, t = ereignis["pull_request"], rt(ereignis)
        for seite in range(1, ENTWURF_SEITEN + 1):
            liste = self.gh_json("pulls?state=closed&sort=updated&direction=desc&per_page=100&page=%d" % seite)
            for p in liste or []:
                m = re.match(r"merge queue: checking #(\d+)\b", p.get("title") or "")
                zu = p.get("closed_at")
                if m and int(m.group(1)) == nr and zu and t - ENTWURF_FRIST <= dt(zu) <= t:
                    sha = (p.get("head") or {}).get("sha")
                    d = self.gh_json("actions/runs?head_sha=%s&per_page=100" % sha) if sha else None
                    laeufe = [r for r in (d or {}).get("workflow_runs", []) if r.get("conclusion") == "failure"]
                    return laeufe[0]["id"] if laeufe else None
            if len(liste or []) < 100 or dt((liste[-1].get("updated_at") or zt(t))) < t - ENTWURF_FRIST:
                return None
        return None

    # git ---------------------------------------------------------------------------------------------------
    def herkunft(self, test):
        """Ticket aus dem letzten Commit an der Testdatei (bis 3 Commits zurueck), sonst an der Quelle laut Dateiname."""
        datei = test.split("::")[0]
        if datei not in self._herkunft:
            ergebnis = {"ticket": None, "commit": None}
            quelle = re.sub(r"^tests/test_", "scripts/", datei)
            for pfad in [datei] + ([quelle] if quelle != datei else []):
                text = self._git("log", "-%d" % HERKUNFT_COMMITS, "--format=%h%x1f%s", "origin/main", "--", pfad)
                zeilen = [z.split("\x1f", 1) for z in text.splitlines() if "\x1f" in z]
                if zeilen and ergebnis["commit"] is None:
                    ergebnis["commit"] = "%s %s" % tuple(zeilen[0])
                for sha, betreff in zeilen:
                    m = re.search(r"#(\d+)", betreff)
                    if m:
                        ergebnis.update(ticket=int(m.group(1)), commit="%s %s" % (sha, betreff))
                        break
                if ergebnis["ticket"] is not None:
                    break
            self._herkunft[datei] = ergebnis
        return self._herkunft[datei]


def git_standard(*args):
    try:
        p = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=ww.ts.GH_ZEITLIMIT, cwd=str(worker_tafel.auftrag_ort_statt(Path(__file__).resolve().parents[1])),
                           **start_hilfe.verborgen_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        raise SchlangeFehler("git-fehler", str(exc)[:200]) from None
    if p.returncode:
        raise SchlangeFehler("git-fehler", (p.stderr or p.stdout).strip()[:200])
    return p.stdout


def wache_standard():
    import worker_runner
    return worker_runner.wache_lesen(worker_runner.orca_lauf)


# --- Ablage lesen -----------------------------------------------------------------------------------------------
def alte_faelle():
    aus = []
    for z in ablage.faelle_lesen(ROUTINE):
        try:
            t = json.loads(z["text"])
        except ValueError:
            continue
        if isinstance(t, dict) and t.get("kennung"):
            aus.append({"kennung": t["kennung"], "text": t, "offen": bool(z["offen"]),
                        "abgelegt": z.get("abgelegt_utc")})
    return aus


def fenster_bestimmen(l):
    normal = l.jetzt - NORMALFENSTER
    if l.fenster_ab is not None:
        ab = l.fenster_ab
    else:
        marke = ablage.marke_lesen()
        if marke:
            ab = dt(marke) - UEBERLAPP
        else:
            ab = normal
            start = ablage.aeltester_start(ROUTINE, eigenen_ausnehmen=True)
            if start:
                ab = min(ab, dt(start) - NORMALFENSTER)
    bis = l.fenster_bis if l.fenster_bis is not None else l.jetzt
    return ab, bis, ab < normal


def lies_ereignisse(l, typen, ab, bis, nachsicht):
    """Ereignisse in Teilfenstern zu hoechstens 92 Tagen; (Liste je id einmal, Luecke wegen Aufbewahrung)."""
    je_id, luecke, a = {}, False, ab
    while a < bis:
        b = min(a + TEILFENSTER, bis)
        try:
            for e in l.mergify.events(typen, a, b):
                je_id[e.get("id", id(e))] = e
        except MergifyFehler as exc:
            if not (nachsicht and exc.aufbewahrung):
                raise
            luecke = True
        a = b
    return list(je_id.values()), luecke


# --- Test-Analyse eines Austritts -------------------------------------------------------------------------------
def analysiere(l, ereignis):
    meta = ereignis.get("metadata") or {}
    pruefungen = [c for c in (meta.get("unsuccessful_checks") or []) if isinstance(c, dict)]
    namen = sorted({c["name"] for c in pruefungen if c.get("name")})
    lauf_ids = []
    for c in pruefungen:
        m = re.search(r"/actions/runs/(\d+)", c.get("details_url") or c.get("url") or "")
        if m and int(m.group(1)) not in lauf_ids:
            lauf_ids.append(int(m.group(1)))
    if not lauf_ids:
        ersatz = l.entwurf_lauf(ereignis)
        lauf_ids = [] if ersatz is None else [ersatz]
    leer = {"tests": [], "runner": [], "runner_je_test": {}, "lauf_url": None, "links": [], "vermerk": None}
    if not lauf_ids:
        return dict(leer, vermerk="Lauf nicht zuordenbar")
    rot, je_test, abgelaufen = [], defaultdict(set), False         # Test -> Rechner, auf denen er scheiterte
    for lauf_id in lauf_ids:                        # jeder Lauf genau einmal, auch bei mehreren Checks daraus
        jobs = l.jobs(lauf_id)
        if jobs is None:
            abgelaufen = True
            continue
        for j in (j for j in jobs if j.get("conclusion") == "failure"):
            rot.append(j)
            log = l.gh_text("actions/jobs/%s/logs" % j.get("id"), abgelaufen_ok=True)
            if log is None:
                abgelaufen = True
                continue
            for name, _ in ww.namen_aus_log(log):
                je_test[name].update([j["runner_name"]] if j.get("runner_name") else [])
    ergebnis = dict(leer, lauf_url="%s/actions/runs/%d" % (REPO_URL, lauf_ids[0]),
                    links=[j["html_url"] for j in rot if j.get("html_url")])
    if je_test:
        return dict(ergebnis, tests=sorted(je_test), runner=sorted(set().union(*je_test.values())),
                    runner_je_test={t: sorted(r) for t, r in je_test.items()})
    ergebnis["runner"] = sorted({j["runner_name"] for j in rot if j.get("runner_name")})
    ergebnis["vermerk"] = ("Testname nicht lesbar (Log abgelaufen)" if abgelaufen else
                           "Test nicht zuordenbar (Check %s)" % (", ".join(namen) or "unbekannt"))
    return ergebnis


# --- Auswertung ------------------------------------------------------------------------------------------------
def _mitglied(kennung, nr, tests, austritt, runner_je_test, neu):
    return {"kennung": kennung, "nr": nr, "tests": list(tests), "zeit": dt(austritt), "austritt": austritt,
            "runner_je_test": runner_je_test, "neu": neu}


def auswerten(l):
    jetzt, echt = l.jetzt, not l.nur_pruefen
    zeilen = alte_faelle()
    bekannt = {z["kennung"]: z for z in zeilen}
    laufend = [z for z in zeilen if z["offen"] and not z["text"].get("beendet")]
    beendete = [z for z in zeilen if z["offen"] and z["text"].get("beendet")]
    gemessen = zt(jetzt)

    # 1. Laenge der Schlange (Menge)
    status, _ = l.mergify.get("merge-queue/status")
    mitglieder = queue_mitglieder(status)
    laenge = len(mitglieder)

    # 2. Fenster und Austritte
    ab, bis, nachhol = fenster_bestimmen(l)
    leaves, luecke = lies_ereignisse(l, (LEAVE,), ab, bis, nachhol)
    austritte = [e for e in leaves if isinstance(e.get("pull_request"), int)
                 and (e.get("metadata") or {}).get("merged") is False and ab <= rt(e) <= bis]

    # 3. Stau
    s2_laufend = [z for z in laufend if z["text"].get("stau_art") == "S2"]
    s1_laufend = [z for z in laufend if z["text"].get("stau_art") == "S1"]
    rueck = jetzt - RUECKBLICK
    ev_rueck, ev_alt, ev_luecke = [], [], False
    if laenge > 0 or s2_laufend:
        ev_rueck, _ = lies_ereignisse(l, (ENTER, LEAVE), rueck, jetzt, False)
    aelteste = min([dt(z["text"]["beginn_utc"]) for z in s2_laufend], default=None)
    if aelteste is not None and aelteste < rueck:
        ev_alt, ev_luecke = lies_ereignisse(l, (ENTER, LEAVE), aelteste, rueck, True)
    ev_gesamt = ev_alt + ev_rueck
    s2 = s2_bewerten(ev_rueck, mitglieder, rueck, jetzt, l.warnungen) if laenge > 0 else None
    beendet_jetzt = {}      # kennung -> (bis_dt, ungewiss)
    for z in s1_laufend:
        t = z["text"]
        alt = nachhol and dt(t.get("gemessen_utc") or t["beginn_utc"]) < jetzt - NORMALFENSTER
        if alt and laenge > STAU_S1_MAX:
            beendet_jetzt[z["kennung"]] = (jetzt, True)
        elif laenge <= STAU_S1_MAX:
            beendet_jetzt[z["kennung"]] = (jetzt, False)
    for z in s2_laufend:
        t = z["text"]
        beginn = dt(t["beginn_utc"])
        ende = s2_ende(ev_gesamt, mitglieder, beginn, jetzt, laenge)
        luecke_alt = nachhol and dt(t.get("gemessen_utc") or t["beginn_utc"]) < jetzt - NORMALFENSTER
        if ende is not None:
            beendet_jetzt[z["kennung"]] = (ende, ev_luecke)           # Strecke nicht abrufbar: Ende ungewiss
        elif ev_luecke or luecke_alt:
            beendet_jetzt[z["kennung"]] = (jetzt, True)               # leere Antwort belegt kein Ende (R50)
    neue_stau = []
    if laenge > STAU_S1_MAX and not any(z["kennung"] not in beendet_jetzt for z in s1_laufend):
        zeiten = sorted(einreihzeit(e) for e in ev_rueck if e.get("type") == ENTER and e.get("pull_request") in mitglieder)
        beginn = zeiten[STAU_S1_MAX] if len(zeiten) > STAU_S1_MAX and not nachhol else jetzt
        neue_stau.append(("S1", beginn))
    if s2 and s2["erfuellt"] and not any(z["kennung"] not in beendet_jetzt for z in s2_laufend):
        neue_stau.append(("S2", jetzt if nachhol else s2["beginn"]))

    # 4. Austritte klassifizieren
    neue = []
    for ev in sorted(austritte, key=lambda e: (rt(e), str(e.get("id")))):
        meta = ev.get("metadata") or {}
        kennung = "austritt:%d:%s" % (ev["pull_request"], ev.get("id") or ev["received_at"])
        if kennung in bekannt:
            continue
        code, grund = meta.get("dequeue_code") or "", meta.get("reason") or ""
        if code in KONFLIKT_CODES or (code == "PR_DEQUEUED" and "-conflict" in grund):
            roh = "konflikt"
        elif code == "CHECKS_FAILED":
            roh = "test"
        else:
            roh = "anders"
        n = {"kennung": kennung, "nr": ev["pull_request"], "austritt": ev["received_at"], "code": code, "roh": roh,
             "tests": [], "runner": [], "runner_je_test": {}, "lauf_url": None, "links": [], "vermerk": None}
        if roh == "test":
            n.update(analysiere(l, ev))
        neue.append(n)

    # 5. Ketten ueber die ganze Austrittsmenge, erst danach die Arten
    mitglieder_menge = []
    for z in zeilen:
        t = z["text"]
        if t.get("tests") and t.get("austritt_utc") and t.get("nr"):
            mitglieder_menge.append(_mitglied(t["kennung"], t["nr"], t["tests"], t["austritt_utc"],
                                              t.get("runner_je_test") or {}, False))
    neue_ids = set()
    for n in neue:
        if n["roh"] == "test" and n["tests"]:
            mitglieder_menge.append(_mitglied(n["kennung"], n["nr"], n["tests"], n["austritt"], n["runner_je_test"],
                                              True))
            neue_ids.add(n["kennung"])
    gruppen = ketten_bilden(mitglieder_menge)
    ketten_von = defaultdict(list)
    for k in gruppen:
        for m in k["mitglieder"]:
            ketten_von[m["kennung"]].append(k)
    meldungen = {}
    for k in gruppen:
        neu_m = [m for m in k["mitglieder"] if m["neu"]]
        if neu_m:
            alte = sorted({m["nr"] for m in k["mitglieder"] if not m["neu"]})
            meldungen[k["id"]] = meldungstext(k, neu_m, alte, l.herkunft(k["test"])["ticket"])

    def gruppen_felder(kennung, neu):
        ks = ketten_von.get(kennung, [])
        return {"gruppe": [k["id"] for k in ks],
                "meldung": {k["id"]: meldungen[k["id"]] for k in ks if neu and k["id"] in meldungen}}

    def gruppen_text(kennung):
        zeilen_ = []
        for k in ketten_von.get(kennung, []):
            je = rechner_je_pr(k)
            zeilen_.append("Gruppe aus %s zu %s (ab %s UTC): %s; %s; %s" % (
                zahl_prs(len(k["prs"])), k["test"], hhmm(k["ab"]),
                ", ".join("#%d%s" % (p, " (%s)" % ", ".join(je[p]) if je[p] else "") for p in k["prs"]),
                rechner_satz(k), test_herkunft(k["test"])))
        return " | ".join(zeilen_)

    def herkunft_satz(ticket, commit, pr_ref=None):
        if pr_ref is not None:
            return ("Herkunft: Ticket #%d (aus dem Zweig %s)" % (ticket, pr_ref) if ticket else
                    "Herkunft unbekannt (Zweig %s ohne Ticket-Nummer)" % pr_ref)
        if ticket:
            return "Herkunft des Tests: Ticket #%d (letzter Commit an der Testdatei: %s)" % (ticket, commit)
        return "Herkunft unbekannt (letzter Commit an der Testdatei: %s)" % (commit or "keiner gefunden")

    def test_herkunft(test):
        h = l.herkunft(test)
        return herkunft_satz(h["ticket"], h["commit"])

    def fall_aus(basis, art, neu):
        """Schreibfertiger Fall: Art, Gruppenfelder, Herkunft und Text."""
        kennung, nr = basis["kennung"], basis["nr"]
        f = dict(basis, grund=art, gemessen_utc=gemessen, **gruppen_felder(kennung, neu))
        ks = ketten_von.get(kennung, [])
        extra = []
        if art == "gemeinsame-ursache":
            f["pr"] = sorted({p for k in ks for p in k["prs"]})
            f["ticket"] = l.herkunft(ks[0]["test"])["ticket"]
            f["herkunft"] = " | ".join("%s: %s" % (t, test_herkunft(t)) for t in f["tests"])
            # gruppierte Tests tragen ihre Herkunft in der Gruppenzeile, die uebrigen Tests des Falls dahinter
            gruppiert = {k["test"] for k in ks}
            extra = [" | ".join([gruppen_text(kennung)] + ["Außerhalb der Gruppen %s: %s" % (t, test_herkunft(t))
                                                          for t in f["tests"] if t not in gruppiert]) + "."]
        else:
            f["pr"] = [nr]
            if "herkunft" not in f or f.get("grund_alt") == "gemeinsame-ursache":
                info = l.pr_info(nr)
                f["ticket"] = ticket_aus_zweig(info["ref"])
                f["herkunft"] = herkunft_satz(f["ticket"], None, info["ref"] or "unbekannt")
        kopf = "PR #%d flog um %s aus der Schlange (%s)." % (nr, f["austritt_utc"], f.get("code") or "ohne Code")
        if art == "konflikt":
            mitte = "Konflikt mit dem Zielzweig: rebase nötig."
        elif art == "einzel" and f.get("tests"):
            mitte = "Test %s schlug fehl, bei keinem anderen PR in dieser Kette." % ", ".join(f["tests"])
        elif art == "einzel" and f.get("vermerk"):
            mitte = f["vermerk"] + "."
        elif art == "einzel":
            mitte = "Austritt aus anderem Grund (%s)." % (f.get("code") or "unbekannt")
        else:
            mitte = "Ein Test scheitert bei mehreren PRs: aus den Läufen ist nicht entscheidbar, ob main oder die " \
                    "Umgebung schuld ist."
        teile = [kopf, mitte] + extra
        if f.get("runner"):
            teile.append("Rechner: %s." % ", ".join(f["runner"]))
        if f.get("lauf_url"):
            teile.append("Lauf: %s." % f["lauf_url"])
        if art != "gemeinsame-ursache":
            teile.append(f["herkunft"] + ".")
        f["detail"] = " ".join(t for t in teile if t)
        return f

    ausgabe, neue_faelle = [], []
    for n in neue:
        art = ("konflikt" if n["roh"] == "konflikt" else
               "gemeinsame-ursache" if ketten_von.get(n["kennung"]) else "einzel")
        basis = {"kennung": n["kennung"], "nr": n["nr"], "austritt_utc": n["austritt"], "code": n["code"],
                 "tests": n["tests"], "runner": n["runner"], "runner_je_test": n["runner_je_test"],
                 "lauf_url": n["lauf_url"], "links": n["links"], "vermerk": n["vermerk"], "ticket": None}
        f = fall_aus(basis, art, True)
        neue_faelle.append(f)
        ausgabe.append(f)

    # 6. offene Faelle fortschreiben, beenden
    enden = []          # (kennung, von, bis, ungewiss)
    for z in laufend:
        t = z["text"]
        art = t.get("grund")
        if art == "stau":
            if z["kennung"] in beendet_jetzt:
                bis_, ungewiss = beendet_jetzt[z["kennung"]]
                enden.append((z, t.get("gemessen_utc") or t["beginn_utc"], bis_, ungewiss))
            else:
                if t.get("stau_art") == "S1":
                    t = dict(t, pr=sorted(mitglieder), detail=_s1_detail(laenge, sorted(mitglieder)))
                ausgabe.append(dict(t, gemessen_utc=gemessen))
            continue
        if art == "schlange-vollstaendigkeit-unbekannt":
            ausgabe.append(dict(t, gemessen_utc=gemessen))
            continue
        # erst die Gruppenzugehoerigkeit (samt neuer Austritte dieses Takts), dann die passende Schliessregel
        ks = ketten_von.get(t["kennung"], [])
        neu_art = "konflikt" if art == "konflikt" else ("gemeinsame-ursache" if ks else "einzel")
        if "gemeinsame-ursache" in (art, neu_art):
            beendet = not ks or jetzt - max(k["bis"] for k in ks) > KETTE
        else:
            offen = l.pr_info(t["nr"])["offen"]
            if offen is None:       # Zustand nicht belegt: Fall unveraendert, weder beenden noch schliessen
                l.warnungen.append({"hinweis": True, "text": "PR #%d: Zustand nicht lesbar; Fall bleibt unverändert"
                                    % t["nr"]})
                ausgabe.append(dict(t))
                continue
            beendet = not offen
        # ein beendeter Fall behaelt seinen Text, ausser er ist erst in diesem Takt zum Gruppenfall geworden
        if not beendet or (ks and neu_art != art):
            f = fall_aus(dict(t, grund_alt=art), neu_art, False)
            f.pop("grund_alt", None)
        if beendet:
            if ks and neu_art != art:
                z = dict(z, text=f)
            enden.append((z, t.get("gemessen_utc") or t["austritt_utc"], jetzt, False))
            continue
        ausgabe.append(f)
    for z, von, bis_, ungewiss in enden:
        t = z["text"]
        zusatz = "beendet zwischen %s und %s (UTC)%s" % (von, zt(bis_), " — Ende ungewiss" if ungewiss else "")
        ausgabe.append(dict(t, beendet="%s bis %s" % (von, zt(bis_)), beendet_von=von, gemessen_utc=gemessen,
                            detail="%s — %s" % (t.get("detail", ""), zusatz)))

    # 7. neue Stau-Faelle und die Luecke
    for art, beginn in neue_stau:
        kennung = "stau:%s:%s" % (art, zt(beginn))
        if kennung in bekannt:
            continue
        pr = sorted(mitglieder)
        detail = (_s1_detail(laenge, pr) if art == "S1" else
                  "Stau: mehr als 60 Minuten ohne Merge, obwohl %d PRs in der Schlange stehen (seit %s, jetzt %d "
                  "Minuten): %s" % (laenge, zt(beginn), s2["minuten"], ", ".join("#%d" % p for p in pr)))
        f = {"kennung": kennung, "nr": 0, "grund": "stau", "stau_art": art, "beginn_utc": zt(beginn), "detail": detail,
             "ticket": None, "pr": pr, "tests": [], "runner": [], "lauf_url": None, "links": [], "austritt_utc": None,
             "meldung": {}, "gruppe": [], "gemessen_utc": gemessen}
        neue_faelle.append(f)
        ausgabe.append(f)
    if nachhol:
        l.warnungen.append({"hinweis": True, "text": "Nachholfenster %s–%s abgefragt" % (zt(ab), zt(bis))})
        kennung = "schlange-vollstaendigkeit:%s" % zt(ab)
        if kennung not in bekannt:
            f = {"kennung": kennung, "nr": 0, "grund": "schlange-vollstaendigkeit-unbekannt",
                 "detail": "Nachholfenster ab %s, Vollständigkeit unbelegt (Aufbewahrung ungemessen)" % zt(ab),
                 "ticket": None, "pr": [], "tests": [], "runner": [], "lauf_url": None, "links": [],
                 "austritt_utc": None, "meldung": {}, "gruppe": [], "gemessen_utc": gemessen}
            neue_faelle.append(f)
            ausgabe.append(f)

    # 8. Schliessen: nur beendete Faelle, nach einem erfolgreichen Wachlauf der Chef-Wache nach der Ablage
    schliessbar = []
    if beendete:
        try:
            wachen = l.wache()
        except Exception as exc:    # Orca nicht lesbar: beendet-aber-offen bleibt, kein Fehlerlauf
            wachen = []
            l.warnungen.append({"hinweis": True, "text": "Chef-Wache nicht lesbar; beendet-aber-offen bleibt: %s"
                                % str(exc)[:120]})
        for z in beendete:
            abgelegt = z["text"].get("beendet_abgelegt_utc") or z["abgelegt"]
            if abgelegt and any(dt(w) > dt(abgelegt) for w in wachen):
                schliessbar.append(z)
            else:
                ausgabe.append(dict(z["text"]))
    geraeumt = [{"nr": z["text"].get("nr", 0), "grund": z["text"].get("grund"), "kennung": z["kennung"]}
                for z in schliessbar]

    zaehlung = {"laenge": laenge, "austritte_im_fenster": len(austritte), "neue_faelle": len(neue_faelle),
                "offene_faelle": len(ausgabe), "geraeumt": len(geraeumt), "stau_s1": laenge > STAU_S1_MAX,
                "stau_s2": bool(s2 and s2["erfuellt"]), "nachholfenster": nachhol,
                "mergify_aufrufe": l.mergify.aufrufe, "gh_aufrufe": l.gh_aufrufe}
    ausgabe.sort(key=lambda f: (f.get("austritt_utc") or "", f["kennung"]))
    bericht = {"uebersprungen": [], "zaehlung": zaehlung}
    if echt:
        bericht.update(melden=ausgabe, geraeumt=geraeumt, schliessen=[z["kennung"] for z in schliessbar],
                       warnungen=l.warnungen)
        if l.fenster_ab is None and l.fenster_bis is None:
            bericht["marke_bis"] = zt(bis)
    else:
        alt = sorted((dict(z["text"]) for z in zeilen if z["offen"]), key=lambda f: (f.get("austritt_utc") or "",
                                                                                    f["kennung"]))
        hinweise = [{"hinweis": True, "text": "Prüflauf: würde neu melden: %s" % f["detail"]} for f in neue_faelle]
        hinweise += [{"hinweis": True, "text": "Prüflauf: würde beenden: %s" % z["kennung"]} for z, *_ in enden]
        bericht.update(melden=alt, geraeumt=[], schliessen=[], waere_geraeumt=geraeumt,
                       warnungen=l.warnungen + hinweise)
    return bericht


def _s1_detail(laenge, pr):
    return "Stau: mehr als 5 in der Schlange (%d): %s" % (laenge, ", ".join("#%d" % p for p in pr))


def klartext(b):
    zeilen = ["schlange · melden %d · geräumt %d · Länge %s" % (len(b["melden"]), len(b["geraeumt"]),
                                                              b["zaehlung"]["laenge"])]
    zeilen += ["- #%s %s: %s" % (f["nr"], f["grund"], f["detail"]) for f in b["melden"]]
    zeilen += ["Hinweis: " + w["text"] for w in b["warnungen"]]
    return "\n".join(zeilen)


def main(argv=None, *, transport=None, gh=None, git=None, wache=None, jetzt=None, umgebung=None):
    ap = argparse.ArgumentParser(description="Worker-Routine schlange: Merge-Schlange von Mergify beobachten.")
    ap.add_argument("--json", action="store_true", help="genau ein JSON-Objekt auf stdout")
    ap.add_argument("--nur-pruefen", action="store_true", help="nur lesen und rechnen, nichts Neues melden")
    ap.add_argument("--trocken", action="store_true", help="wie --nur-pruefen")
    ap.add_argument("--fenster-ab", metavar="ZEIT", help="historischer Probeabruf, nur mit --nur-pruefen")
    ap.add_argument("--fenster-bis", metavar="ZEIT", help="Ende des Probefensters, nur mit --nur-pruefen")
    args = ap.parse_args(argv)
    nur_pruefen = args.nur_pruefen or args.trocken
    if (args.fenster_ab or args.fenster_bis) and not nur_pruefen:
        ap.error("--fenster-ab/--fenster-bis gelten nur zusammen mit --nur-pruefen")
    umgebung = os.environ if umgebung is None else umgebung
    key = umgebung.get("MERGIFY_KEY") or ""
    client = Mergify(transport or transport_standard, key)
    try:
        if not key:
            raise SchlangeFehler("schluessel-fehlt", "Umgebungsvariable MERGIFY_KEY nicht gesetzt")
        l = Lauf(client, gh or ww.gh_standard, git or git_standard, wache or wache_standard,
                 jetzt or datetime.datetime.now(UTC), nur_pruefen,
                 dt(args.fenster_ab) if args.fenster_ab else None, dt(args.fenster_bis) if args.fenster_bis else None)
        bericht = auswerten(l)
    except (SchlangeFehler, ablage.WorkerFehler) as exc:
        print("FEHLER · schlange · %s" % client.rein(" ".join(str(exc).split()))[:400], file=sys.stderr)
        return 1
    bericht["nur_pruefen"] = nur_pruefen
    print(json.dumps(bericht, ensure_ascii=False) if args.json else klartext(bericht))
    return 0


if __name__ == "__main__":
    for _strom in (sys.stdout, sys.stderr):
        if hasattr(_strom, "reconfigure"):
            _strom.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
