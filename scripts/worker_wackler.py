#!/usr/bin/env python3
"""Worker-Routine `wackler` (SYS-WORKER-01 W3, #1898): wackelnde Tests im Workflow `ks-tests-pc` finden.

Ein Wackler ist ein Test, der im selben Stand mal rot und mal gruen lief. Das Skript liest die Laeufe des
Fensters (`--tage`, Standard 7) und sucht rote Laeufe mit gruenem Gegenstueck auf zwei Wegen:
(a) Wiederholungsversuche desselben Laufs, (b) verschiedene Laeufe mit gleichem Git-Baum (Merge-Queue).
Je rotem Lauf wird die Ursache eingeordnet (Test, Rechner-Abriss, Umgebung, Zaehl-Vergleich); als Wackler gemeldet
wird nur ein Test, den das JUnit des gruenen Laufs als bestanden fuehrt. Ohne lesbares JUnit gibt es hoechstens
einen Verdacht, der nie gemeldet wird.

Aufruf: python scripts/worker_wackler.py [--tage N] [--json] [--nur-pruefen]
`--nur-pruefen` wird angenommen und aendert nichts (das Skript liest ohnehin nur: nur `gh api` mit GET, keine
Datei, kein git). Mit --json genau ein JSON-Objekt auf stdout; Meldungen auf stderr.
Exit 0 = Lauf durchgelaufen (auch mit Warnungen oder null Faellen); Exit 1 bei fehlendem tenacity,
harten gh-Fehlern, einer zu vollen Suche oder unbrauchbaren Antworten. Lesende HTTP 500/502/503/504 werden
nach 5 s einmal wiederholt; erschoepfte Job-Logs bleiben sichtbare Luecken. HTTP 410/404 bei Log und Artefakt
bedeutet Aufbewahrung abgelaufen. Kein Ersatzweg, kein Teilbericht aus halben Grunddaten.

Die gh-Aufrufe sind einspritzbar (`gh`, `gh_bin`); die Tests nutzen Fakes, kein Netz.
"""
import argparse
import datetime
import io
import json
import math
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ticket_sitzung as ts
from start_hilfe import verborgen_kwargs

# --- Pipeline-Werte (Wert · Quelle · Konsequenz) ---------------------------------------------------------
# Zeitfenster 7 Tage. Quelle: JUnit-Artefakt wird 7 Tage aufbewahrt (ks-tests-pc.yml:101 Kommentar, :1042 `retention-days: 7`); der Lauf geschieht
# zweimal woechentlich (Montag und Donnerstag, hoechstens 4 Tage Abstand). Folge: Faelle aelter als 7 Tage fallen aus dem Bericht.
TAGE_STANDARD = 7
# Scheibe der Lauf-Abfrage 2 Tage. Quelle: Eigenwert, haelt jede Suche klar unter der Obergrenze (gemessen 2026-11-14:
# 1662 Laeufe in 22 Tagen, also rund 150 je 2 Tage). Folge: mehr Abfragen, nie abgeschnittene.
SCHEIBE_TAGE = 2
# Obergrenze 1000 Treffer je Suche. Quelle: GitHub-REST-Suche mit Filter `created`, Angabe aus dem Gedaechtnis des
# Plans, nicht abgerufen (der Router prueft sie in E4). Folge: ab 1000 Laeufen in einer Scheibe lauter Abbruch.
SUCHE_OBERGRENZE = 1000
# Umgebungs-Schwelle 10 rote Tests je Teil-Job nach Abzug der Signatur-Treffer. Quelle: BAUCH zwischen gemessen 1 bis 3
# bei echten Wacklern und 252 beim Umgebungsfall (Befund-Akte MEMO_Ticketweg-Befunde, Zeile 80); der Router prueft sie
# in E4 an echten Laeufen. Folge: ab 10 gilt der ganze Job als Massenausfall der Umgebung, nie als viele Wackler.
UMGEBUNG_SCHWELLE = 10
# Signaturen (klein geschrieben verglichen): Windows-Text "Programm kann nicht ausgefuehrt werden" und Fehlercode
# 0xC0000142. `WinError 32` ist KEINE Signatur (echter Wackler).
UMGEBUNG_SIGNATUREN = ("kann nicht ausgef", "0xc0000142")
# --- W13 (#2807): Wiederkehrer als Verdacht, Nachmessung nach Fix ----------------------------------------------
# Verdacht ab 3 verschiedenen Git-Baeumen, in denen der Test der EINZIGE rote war. Quelle: Messung 2026-11-14 bis 2026-11-21
# (Messungen messungen_W13, SYS-WORKER-01): bei 2 Baeumen 16 Tests, bei 3 zehn, bei 4 fuenf; 3 findet
# test_beispiel_25. Folge: weniger als 3 Rote werden nie gemeldet, ein seltener Wackler braucht laenger.
# Neubewertung, wenn die Abnahme mehr als 7 neue Verdachts-Faelle im ersten Lauf liefert.
VERDACHT_BAEUME = 3
# An mindestens 2 verschiedenen UTC-Tagen. Quelle: Messung (7 von 10 Tests mit 3 Baeumen haben 2 oder mehr Tage; ein defekter
# Ticket-Zweig erzeugt mehrere Baeume an einem Tag). Folge: ein an einem Tag gehaeuft roter Test wartet auf einen zweiten Tag.
VERDACHT_TAGE = 2
# Rot-Anteil hoechstens 0,5: BAUCH (Messbereich der 7 Tests 1 bis 8 %). Folge: darueber gilt der Test als kaputt, nicht als
# wackelnd ("dauerhaft rot", nicht gemeldet).
ROT_ANTEIL_MAX = 0.5
# Irrtum 5 % (statistischer Standard, 95 % Vertrauen): ein weiter wackelnder Test, der in n Laeufen nie rot war, hat die
# Wahrscheinlichkeit (1-p)^n; n >= ln(0,05)/ln(1-p) bestimmt M. Kein Hoechstwert.
IRRTUM = 0.05
# Untergrenze 20 gruene Laeufe: BAUCH (wirkt nur bei p ueber 14 %).
M_MINDEST = 20
# Keine eigene Stoppuhr; bestehend sind die 60 s je gh-Aufruf in ts._gh (GH_ZEITLIMIT, ticket_sitzung.py:260).
# `nr` der melden-Eintraege ist 0 (ein Test hat keine Ticket-Nummer); Schluessel (0, "wackler", "<pfad::testname>").
NR_TEST = 0

WORKFLOW = "ks-tests-pc.yml"
# Ticket-Repo ausdruecklich, nie aus dem Arbeitsordner (`{owner}/{repo}` traefe aus der Werkzeug-Kopie das falsche).
REPO = "repos/%s/" % ts.TICKET_REPO
JQ_LAEUFE = ".workflow_runs[] | {id, run_attempt, head_sha, conclusion, event, created_at, html_url}"
ABGELAUFEN = (404, 410)
# W17/F13: zwei Gesamtversuche, einmal 5 s wie zu_hans.gh; Dauer fuer Erholung ist BAUCH,
# kein Heilungsbeweis. Nur diese Servercodes; keine neue Gesamt-Stoppuhr.
SERVERFEHLER = (500, 502, 503, 504)
WIEDERHOL_VERSUCHE = 2
WIEDERHOL_PAUSE_S = 5
# JUnit-Beleg hoechstens 7 Tage alt. Quelle: Aufbewahrung der Artefakte 7 Tage (ks-tests-pc.yml:101 Kommentar, :1042 `retention-days: 7`). Folge: ein aelterer
# gruener Lauf gilt als "JUnit nicht lesbar" (Verdacht oder unbestaetigt), auch wenn das Artefakt noch nicht als abgelaufen markiert ist.
JUNIT_TAGE = 7
JOB_SAMMEL = "ks-tests"
# Seitengroesse der gh-Listen (Jobs, Artefakte). Quelle: GitHub-REST-Obergrenze 100 je Seite. Folge: weitere Seiten werden
# gelesen; fehlen Eintraege gegenueber total_count, bricht der Lauf laut ab (nie still kuerzen).
SEITE_GROESSE = 100
# Lebenszeichen auf stderr: je Lauf-Scheibe und je 100 gelesener Commit-Baeume (stdout bleibt reines JSON, keine Stoppuhr).
FORTSCHRITT_SHAS = 100
# Schrittnamen koennen Zusaetze tragen (ältere Laeufe: "Testlauf (Bau-Auswahl, xdist 6)", gemessen am Lauf 40797149415):
# darum gilt der Name als Praefix mit optionaler Klammer, nie als exakter Vergleich.
SCHRITT_TESTLAUF = re.compile(r"^Testlauf \(Bau-Auswahl(?![\w])")
SCHRITTE_MASSSTAB = ("Skip-Vergleich", "Testlisten-Vergleich")


def _ist(name, basen):
    """Trifft der Schritt-/Jobname eine der Basen, auch mit Zusatz in Klammern ("Skip-Vergleich (x)")?"""
    name = str(name)
    return any(name == b or name.startswith(b + " (") for b in ((basen,) if isinstance(basen, str) else basen))


SCHRITTE_FOLGE = ("Teile je Job pruefen", "Ergebnis von Vorlauf und Haelften pruefen")
ZAEHLT = ("success", "failure")
FEHLER_ZEILE = re.compile(r"(?:^|\s)(?:FAILED|ERROR) ([\w./\\-]+\.py)(.*)$")
# Die vier Zeilen, mit denen scripts/ci_teststufe.py:117-124 die volle Auswahl meldet (Rueckgabe "voll", :125), je am Zeilenende.
STUFE_VOLL = re.compile(r"(?:Stufe voll(?: \(KS_TESTSTUFE nicht gesetzt\))?"
                        r"|Stufe aus: .* - fahre voll"
                        r"|::warning::KS_TESTSTUFE='[^']*' unbekannt .{1,3} fahre voll)\s*$")
STUFE_LEICHT = re.compile(r"Stufe leicht: (\d+) Dateien ausgelassen: (.*?)\s*$")
UNBESTAETIGT_JUNIT = "im grünen Lauf nicht als bestanden belegt"
UNBESTAETIGT_MEHRDEUTIG = "Testname nicht eindeutig"


class GhFehler(Exception):
    """Ein fehlgeschlagener gh-Aufruf; `status` = HTTP-Status aus dem Text oder None."""

    def __init__(self, status, text):
        super().__init__(text)
        self.status = status
        self.text = text


class WacklerFehler(Exception):
    """Lauf-Fehler: das Skript endet laut mit Exit 1."""


def _status_aus(text):
    m = re.search(r"HTTP (\d{3})", text or "")
    return int(m.group(1)) if m else None


def gh_standard(*args):
    """Text-Aufruf ueber die gh-Naht von ticket_sitzung; deren SystemExit wird zum GhFehler."""
    try:
        return ts._gh(*args)
    except SystemExit as exc:
        text = str(exc.code)
        raise GhFehler(_status_aus(text), text) from None


def gh_bin_standard(*args):
    """Binaer-Aufruf (Artefakt-Zip) ueber dieselbe gh-Naht, Fehler wie `_gh`: laut, ohne Wiederholung."""
    import welle_merge as wm
    try:
        p = subprocess.run([*wm._gh_befehl(), *args], capture_output=True, timeout=ts.GH_ZEITLIMIT,
                           cwd=str(ts.SKRIPTE), env=wm.gh_umgebung(args), **verborgen_kwargs())
    except FileNotFoundError:
        raise GhFehler(None, "`gh` nicht gefunden") from None
    except subprocess.TimeoutExpired:
        raise GhFehler(None, "`gh %s` ohne Antwort nach %d s" % (" ".join(args[:2]), ts.GH_ZEITLIMIT)) from None
    if p.returncode != 0:
        text = (p.stderr or p.stdout).decode("utf-8", "replace").strip()
        raise GhFehler(_status_aus(text), "`gh %s` fehlgeschlagen: %s" % (" ".join(args[:2]), text))
    return p.stdout


class _Lauf:
    """Zustand eines Auswerte-Laufs: Einspritzung, Zwischenspeicher, Sammelstellen."""

    def __init__(self, gh, gh_bin, fortschritt=None):
        try:
            import tenacity
        except ImportError as exc:
            raise WacklerFehler("tenacity nicht installiert. Installation: python -m pip install -r requirements-worker.txt") from exc
        self.tenacity = tenacity
        self.nicht_ausgewertet = {}
        self.log_fehler, self.vorlaeufig = {}, set()
        self.gh, self.gh_bin = gh, gh_bin
        self.jobs, self.logs, self.junit, self.baeume = {}, {}, {}, {}
        self.uebersprungen, self.warnungen = [], []
        self.bis = None
        self.log_gemeldet = set()
        self.fortschritt = fortschritt or (lambda text: None)
        self.bekannt = {}                 # W13: gespeicherte Versuche {(lauf_id, versuch): Zeile}
        self.einheiten = []               # W13: alle Versuche mit Ausgang success/failure (von wechsel_finden)
        self.vergleiche = {}              # W13: {(fix_commit, sha): True|False|None}

    def lesen(self, transport, *args):
        """Ein logischer GET, einschliesslich kompletter --paginate-Ausgabe; Parsing bleibt ausserhalb."""
        t = self.tenacity
        endpunkt = " ".join(args)

        def vor_pause(zustand):
            exc = zustand.outcome.exception()
            self.fortschritt("[wackler] %s: HTTP %s, Versuch %d/%d; Pause %s s, Wiederholung"
                             % (endpunkt, exc.status, zustand.attempt_number, WIEDERHOL_VERSUCHE,
                                WIEDERHOL_PAUSE_S))

        wiederholung = t.Retrying(
            stop=t.stop_after_attempt(WIEDERHOL_VERSUCHE), wait=t.wait_fixed(WIEDERHOL_PAUSE_S),
            retry=t.retry_if_exception(lambda exc: isinstance(exc, GhFehler) and exc.status in SERVERFEHLER),
            reraise=True, sleep=lambda sekunden: time.sleep(sekunden), before_sleep=vor_pause)
        try:
            wert = wiederholung(transport, *args)
        except GhFehler as exc:
            if wiederholung.statistics["attempt_number"] > 1:
                self.fortschritt("[wackler] %s: Versuch 2/2 fehlgeschlagen, HTTP %s: %s"
                                 % (endpunkt, exc.status, exc.text))
            raise
        if wiederholung.statistics["attempt_number"] > 1:
            self.fortschritt("[wackler] %s: Versuch 2/2 erfolgreich" % endpunkt)
        return wert

    def api(self, pfad, *extra):
        return self.lesen(self.gh, "api", REPO + pfad, *extra)

    def binaer(self, pfad):
        return self.lesen(self.gh_bin, "api", REPO + pfad)

    def json(self, pfad):
        text = self.api(pfad)
        try:
            return json.loads(text)
        except ValueError as exc:
            raise WacklerFehler("Antwort zu %s ist kein JSON: %s" % (pfad, exc)) from exc

    def liste(self, pfad, feld):
        """Alle Eintraege von `feld` einer Listen-Antwort: Seiten (per_page=100) folgen, bis total_count erreicht ist.
        Bleibt die Liste kuerzer als total_count oder fehlt total_count bei voller Seite, endet der Lauf laut (Kuerzung)."""
        items, seite = [], 1
        while True:
            d = self.json("%s%sper_page=%d&page=%d" % (pfad, "&" if "?" in pfad else "?", SEITE_GROESSE, seite))
            teil = d.get(feld) or []
            items += teil
            total = d.get("total_count")
            if total is None:
                if len(teil) >= SEITE_GROESSE:
                    raise WacklerFehler("Liste %s: volle Seite ohne total_count, moegliche Kuerzung" % pfad)
                return items
            if len(items) >= total:
                return items
            if len(teil) < SEITE_GROESSE:
                raise WacklerFehler("Liste %s: %d von %d Eintraegen gelesen, Kuerzung" % (pfad, len(items), total))
            seite += 1

    def warne(self, text):
        self.warnungen.append({"text": text})

    def eintrag(self, r, grund, detail, tests=None, name_quelle=None, job=None, warnung=None):
        """`job`/`warnung` (W13 Runde 5): Einschraenkung des Eintrags; als `_job`/`_warnung` nur im Gedaechtnis gespeichert
        (nicht im Bericht), damit ein gespeicherter Versuch ohne Neu-Klassifizierung weiter EINGESCHRAENKT meldet."""
        e = {"nr": r["run"], "grund": grund, "detail": detail, "lauf_url": r["url"], "zeit": r["created"]}
        if job is not None:
            e["_job"] = job
        if warnung is not None:
            e["_warnung"] = warnung
        if tests is not None:
            e["tests"] = list(tests)
        if name_quelle is not None:
            e["name_quelle"] = name_quelle      # "log": Name aus dem Protokoll gelesen (Anzeige, bestaetigt nie)
        self.uebersprungen.append(e)


def _zeit(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _einheit(run, attempt, conclusion, sha, created, url, letzter=False):
    """letzter = dieser Versuch ist der aktuelle (hoechste) Versuch des Laufs; nur dann ist das JUnit zuordenbar."""
    return {"run": int(run), "attempt": int(attempt), "conclusion": conclusion, "sha": sha,
            "created": created or "", "url": url or "", "letzter": letzter}


# --- Schritt 1: Laeufe holen -------------------------------------------------------------------------------
def laeufe_holen(ctx, von, bis):
    laeufe = {}
    start = von
    while start < bis:
        ende = min(start + datetime.timedelta(days=SCHEIBE_TAGE), bis)
        pfad = "actions/workflows/%s/runs?status=completed&created=%s..%s&per_page=100" % (
            WORKFLOW, _zeit(start), _zeit(ende))
        text = ctx.api(pfad, "--paginate", "--jq", JQ_LAEUFE)
        funde = []
        for zeile in text.splitlines():
            if zeile.strip():
                try:
                    funde.append(json.loads(zeile))
                except ValueError as exc:
                    raise WacklerFehler("Laufliste: Zeile kein JSON (%s): %.80s" % (exc, zeile)) from exc
        if len(funde) >= SUCHE_OBERGRENZE:
            raise WacklerFehler("Fenster zu groß, mögliche Kürzung: %d Läufe in der Scheibe %s..%s (Obergrenze %d)"
                                % (len(funde), _zeit(start), _zeit(ende), SUCHE_OBERGRENZE))
        for e in funde:
            laeufe.setdefault(e["id"], e)
        ctx.fortschritt("[wackler] Läufe bis %s gelesen (%d bisher)" % (_zeit(ende), len(laeufe)))
        start = ende
    return list(laeufe.values())


# --- Schritte 2 und 3: Wechsel-Kandidaten ------------------------------------------------------------------
def wechsel_finden(ctx, laeufe):
    """(kandidaten, rot_ohne_gegenstueck). kandidat = {"r": Einheit, "gs": [(weg, Einheit)]}; Schluessel (run, attempt)."""
    kandidaten = {}
    finale = []
    alle = []                             # alle Versuche (final und frueher) mit Ergebnis success/failure, fuer den Baum-Vergleich
    for e in laeufe:
        if e.get("conclusion") not in ZAEHLT:
            continue
        n = int(e.get("run_attempt") or 1)
        fin = _einheit(e["id"], n, e["conclusion"], e.get("head_sha"), e.get("created_at"), e.get("html_url"), letzter=True)
        finale.append(fin)
        alle.append(fin)
        if n <= 1:
            continue
        # Weg (a): fruehere Versuche desselben Laufs
        einheiten = [fin]
        for k in range(1, n):
            gespeichert = ctx.bekannt.get((fin["run"], k))
            if gespeichert is not None:
                # W13: ein schon gespeicherter fruehere Versuch wird nicht noch einmal abgefragt.
                d = {"conclusion": gespeichert.get("ergebnis"), "run_started_at": gespeichert.get("zeit")}
            else:
                d = ctx.json("actions/runs/%d/attempts/%d" % (fin["run"], k))
            if d.get("conclusion") in ZAEHLT:
                fruehere = _einheit(fin["run"], k, d["conclusion"], fin["sha"],
                                    d.get("run_started_at") or d.get("created_at") or fin["created"],
                                    d.get("html_url") or fin["url"])
                einheiten.append(fruehere)
                alle.append(fruehere)
        gruen = sorted((u for u in einheiten if u["conclusion"] == "success"), key=lambda u: -u["attempt"])
        for u in einheiten:
            if u["conclusion"] == "failure" and gruen:
                k = kandidaten.setdefault((u["run"], u["attempt"]), {"r": u, "gs": []})
                k["gs"].extend(("versuche", g) for g in gruen)
    # Weg (b): gleicher Git-Baum
    gruppen = {}
    for u in alle:
        if u["sha"] not in ctx.baeume:
            baum = ctx.api("git/commits/%s" % u["sha"], "--jq", ".tree.sha").strip()
            if not baum:
                raise WacklerFehler("Commit %s: kein Baum in der Antwort" % u["sha"])
            ctx.baeume[u["sha"]] = baum
            if len(ctx.baeume) % FORTSCHRITT_SHAS == 0:
                ctx.fortschritt("[wackler] Commit-Bäume gelesen: %d" % len(ctx.baeume))
        gruppen.setdefault(ctx.baeume[u["sha"]], []).append(u)
    for gruppe in gruppen.values():
        gruen = [u for u in gruppe if u["conclusion"] == "success"]
        if not gruen:
            continue
        gruen.sort(key=lambda u: u["created"], reverse=True)
        for u in gruppe:
            if u["conclusion"] == "failure":
                k = kandidaten.setdefault((u["run"], u["attempt"]), {"r": u, "gs": []})
                # Gegenstuecke desselben Laufs hat Weg (a) schon; hier zaehlen nur andere Laeufe gleichen Baums
                k["gs"].extend(("gleicher-baum", g) for g in gruen if g["run"] != u["run"])
                if not k["gs"]:
                    del kandidaten[(u["run"], u["attempt"])]
    ohne = [u for u in finale if u["conclusion"] == "failure" and (u["run"], u["attempt"]) not in kandidaten]
    ctx.einheiten = alle
    return kandidaten, len(ohne)


# --- Schritt 4: Klassifikation -----------------------------------------------------------------------------
def _jobs(ctx, einheit):
    schluessel = (einheit["run"], einheit["attempt"])
    if schluessel not in ctx.jobs:
        ctx.jobs[schluessel] = ctx.liste("actions/runs/%d/attempts/%d/jobs" % schluessel, "jobs")
    return ctx.jobs[schluessel]


def _log(ctx, job_id):
    """Job-Log oder Luecke mit strukturiertem Grund: Aufbewahrung oder erschoepfter Serverfehler."""
    if job_id not in ctx.logs:
        try:
            ctx.logs[job_id] = ctx.api("actions/jobs/%s/logs" % job_id)
        except GhFehler as exc:
            if exc.status not in (*ABGELAUFEN, *SERVERFEHLER):
                raise
            ctx.log_fehler[job_id] = exc
            ctx.logs[job_id] = None
    return ctx.logs[job_id]


def _log_grund(ctx, job):
    return "log-serverfehler" if ctx.log_fehler[job["id"]].status in SERVERFEHLER else "log-unlesbar"


def _server_luecke(ctx, r, job, quelle, tests=None):
    """Quellversuch und abhaengigen roten Versuch nicht als abschliessend bekannt exportieren."""
    exc = ctx.log_fehler[job["id"]]
    ctx.vorlaeufig.update(((r["run"], r["attempt"]), (quelle["run"], quelle["attempt"])))
    ctx.nicht_ausgewertet.setdefault(quelle["run"], set()).add(job["id"])
    text = ("Serverfehler nach Wiederholung: Lauf %d, Versuch %d, Job %s (%s), %s; "
            "HTTP %s nach 2 Versuchen: %s; Auswertung eingeschränkt; Testnamen/Beleg unbekannt"
            % (quelle["run"], quelle["attempt"], job["id"], job.get("name"), quelle["url"],
               exc.status, exc.text))
    ctx.eintrag(r, "log-serverfehler", text, tests, job=[quelle["run"], job["id"]], warnung=text)
    if (quelle["run"], job["id"]) not in ctx.log_gemeldet:
        ctx.log_gemeldet.add((quelle["run"], job["id"]))
        ctx.warne(text)


def _name_und_text(rest):
    """(Testname-Rest, Fehlertext): der Name reicht bis zum ersten " - " ausserhalb eckiger Klammern.
    Parameter-Kennungen koennen " - ", "|", "::" und "]" enthalten; darum wird die Klammertiefe gezaehlt."""
    tiefe = 0
    for i, c in enumerate(rest):
        if c == "[":
            tiefe += 1
        elif c == "]" and tiefe:
            tiefe -= 1
        elif tiefe == 0 and rest.startswith(" - ", i):
            return rest[:i], rest[i + 3:]
    return rest, ""


def zeilen_aus_log(log):
    """[(Anzeigename, Fehlertext, roh)] je verschiedener FAILED/ERROR-Zeile; roh = Rest der Zeile nach "FAILED "/"ERROR ".
    Der Anzeigename ist nur eine Lesehilfe (klammerbewusster Schnitt); fuer die Bestaetigung zaehlt nur roh (siehe gegenprobe)."""
    funde = {}
    for zeile in log.splitlines():
        m = FEHLER_ZEILE.search(zeile)
        if m:
            rest = m.group(2).rstrip()
            if not (rest.startswith("::") or rest.startswith(" - ") or not rest):
                continue                  # z. B. "x.pyc": kein Testname
            name, text = _name_und_text(rest)
            roh = (m.group(1) + rest).replace("\\", "/")
            funde.setdefault(roh, ((m.group(1) + name).replace("\\", "/"), text.strip()))
    return [(n, t, roh) for roh, (n, t) in funde.items()]


def namen_aus_log(log):
    """[(Anzeigename, Fehlertext)] ohne Doppelte, in Reihenfolge; Parameter-Kennungen bleiben."""
    funde = {}
    for n, t, _ in zeilen_aus_log(log):
        funde.setdefault(n, t)
    return list(funde.items())


def _schritte_rot(job):
    return [s.get("name", "") for s in job.get("steps") or [] if s.get("conclusion") == "failure"]


def _hat_testlauf(job):
    """Fuehrt der Job einen Testlauf-Schritt? Unabhaengig vom Jobnamen: fruehe Laeufe (bis ~2026-10-29) haben nur einen Job
    "ks-tests" mit dem Testlauf-Schritt darin, spaeter "ks-tests-teil N"."""
    return any(SCHRITT_TESTLAUF.match(str(s.get("name", ""))) for s in job.get("steps") or [])


def _abriss(ctx, job):
    """Traegt der Job die Anmerkung "lost communication" (Rechner-Abriss)?"""
    anm = ctx.json("check-runs/%s/annotations" % job["id"])
    return any("lost communication" in str(a.get("message", "")).lower() for a in anm)


def klassifizieren(ctx, r):
    """Ordnet die roten Jobs von R ein. Rueckgabe: [(Anzeigename, roh)] der Wackler-Kandidaten; alles andere landet in ctx."""
    kandidaten = []
    rot = [j for j in _jobs(ctx, r) if j.get("conclusion") == "failure"]
    testlauf = [j for j in rot if any(SCHRITT_TESTLAUF.match(x) for x in _schritte_rot(j))]
    for j in testlauf:
        if _abriss(ctx, j):
            ctx.eintrag(r, "infrastruktur", "Rechner-Abriss (lost communication) im Job %s" % j.get("name"))
            continue
        log = _log(ctx, j["id"])
        if log is None:
            if _log_grund(ctx, j) == "log-serverfehler":
                _server_luecke(ctx, r, j, r)
                continue
            ctx.nicht_ausgewertet.setdefault(r["run"], set()).add(j["id"])
            warnung = "Lauf %d, Job %s: Log nicht mehr lesbar (HTTP 404/410), Testnamen unbekannt" % (r["run"], j["name"])
            ctx.eintrag(r, "log-unlesbar", "Job-Log von %s nicht mehr lesbar (Aufbewahrung abgelaufen)" % j["name"],
                        job=[r["run"], j["id"]], warnung=warnung)
            ctx.warne(warnung)
            continue
        zeilen = zeilen_aus_log(log)
        if not zeilen:
            ctx.nicht_ausgewertet.setdefault(r["run"], set()).add(j["id"])
            warnung = "Lauf %d, Job %s: Testlauf rot ohne Testnamen im Log (Prozess hart beendet?)" % (r["run"], j["name"])
            ctx.eintrag(r, "unbenannt", "Job %s: Testlauf rot, aber keine FAILED/ERROR-Zeile im Log" % j["name"],
                        job=[r["run"], j["id"]], warnung=warnung)
            ctx.warne(warnung)
            continue
        # Die Signatur gilt fuer die GANZE rohe Zeile (nie fuer einen geratenen Fehlertext-Schnitt). Die Schwelle zaehlt je
        # Test (Anzeigename): ERROR und FAILED desselben Tests sind ein Test.
        # Liefert der Schnitt einen Fehlertext, zaehlt nur dieser (ein Parametername wie test_x[0xC0000142] ist keine
        # Umgebung); liefert er keinen (z. B. offene Klammer im Namen), wird die ganze rohe Zeile durchsucht.
        sig_namen = {n for n, text, roh in zeilen if any(s in (text or roh).lower() for s in UMGEBUNG_SIGNATUREN)}
        alle = list(dict.fromkeys(n for n, _, _ in zeilen))
        sig = [n for n in alle if n in sig_namen]
        rest_namen = [n for n in alle if n not in sig_namen]
        if len(rest_namen) >= UMGEBUNG_SCHWELLE:
            ctx.eintrag(r, "umgebung", "Schwelle: %d rote Tests im Job %s (ab %d), davon %d mit Signatur; Beispiele: %s"
                        % (len(alle), j["name"], UMGEBUNG_SCHWELLE, len(sig), ", ".join(alle[:3])), alle)
            continue
        if sig:
            ctx.eintrag(r, "umgebung", "%d Tests mit Signatur 'kann nicht ausgef…'/0xC0000142 im Job %s; Beispiele: %s"
                        % (len(sig), j["name"], ", ".join(sig[:3])), sig)
        kandidaten += [(n, roh) for n, _, roh in zeilen if n in rest_namen and (n, roh) not in kandidaten]
    ids_testlauf = {j["id"] for j in testlauf}
    for j in rot:
        if j["id"] in ids_testlauf:
            continue
        schritte = _schritte_rot(j)
        massstab = [s for s in schritte if _ist(s, SCHRITTE_MASSSTAB)]
        if massstab:
            for s in massstab:
                ctx.eintrag(r, "massstab", s)
            continue
        echte = [s for s in schritte if not (_ist(j.get("name"), JOB_SAMMEL) and _ist(s, SCHRITTE_FOLGE))]
        if schritte and not echte:
            continue                      # nur Folge roter Teil-Jobs
        if not schritte:
            if _abriss(ctx, j):
                ctx.eintrag(r, "infrastruktur", "Rechner-Abriss (lost communication) im Job %s" % j.get("name"))
            else:
                ctx.eintrag(r, "infrastruktur", "Job %s ohne fehlgeschlagenen Schritt (Infrastruktur)" % j.get("name"))
            continue
        if _abriss(ctx, j):
            ctx.eintrag(r, "infrastruktur", "Rechner-Abriss (lost communication) im Job %s" % j.get("name"))
        elif not testlauf:
            ctx.eintrag(r, "infrastruktur", "Aufbau-Schritt %s rot (kein Rechner-Abriss belegt), Job %s" % (", ".join(echte), j.get("name")))
    if not rot:
        ctx.eintrag(r, "infrastruktur", "kein fehlgeschlagener Job erkennbar")
        ctx.warne("Lauf %d: rot, aber kein fehlgeschlagener Job in der Antwort" % r["run"])
    return kandidaten


# --- Schritt 5: Gegenprobe ---------------------------------------------------------------------------------
def _modul(pfad):
    return re.sub(r"\.py$", "", pfad).replace("\\", "/").replace("/", ".")


def _junit_modul(classname):
    """(Modul, Klasse) aus dem JUnit-classname: alles bis zum ersten gross geschriebenen Abschnitt ist das Modul."""
    teile = (classname or "").split(".")
    for i, seg in enumerate(teile):
        if re.match(r"[A-Z]", seg):
            return ".".join(teile[:i]), ".".join(teile[i:])
    return ".".join(teile), ""


def _zu_alt(ctx, einheit):
    if ctx.bis is None or not einheit.get("created"):
        return False
    try:
        t = datetime.datetime.strptime(einheit["created"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return False
    return ctx.bis - t > datetime.timedelta(days=JUNIT_TAGE)


def junit_lesen(ctx, einheit):
    """({(modul, klasse, name): "bestanden"|"nicht"}, vollstaendig) aller junit-teil-* des Laufs oder None (nicht lesbar).
    vollstaendig = mindestens so viele Artefakte wie Teil-Jobs (ks-tests-teil *) im gruenen Versuch; die Zahl kommt aus den
    Jobs, nicht fest, weil sich die Teilung aendern kann. Fehlen Teile, taugt ein nicht gefundener Test nicht als Widerlegung.
    Nicht lesbar: kein Artefakt, abgelaufen, HTTP 404/410. Gleichnamige Artefakte: das mit der hoechsten id gilt
    (Annahme, der Router prueft sie in E4). Jeder andere Fehler bricht den Lauf ab."""
    run_id = einheit["run"]
    if run_id in ctx.junit:
        return ctx.junit[run_id]
    ctx.junit[run_id] = None
    try:
        liste = ctx.liste("actions/runs/%d/artifacts" % run_id, "artifacts")
        je_name = {}
        for a in liste:
            if str(a.get("name", "")).startswith("junit-teil-"):
                if a["name"] not in je_name or a["id"] > je_name[a["name"]]["id"]:
                    je_name[a["name"]] = a
        if not je_name or any(a.get("expired") for a in je_name.values()):
            return None
        faelle = {}
        for a in je_name.values():
            roh = ctx.binaer("actions/artifacts/%s/zip" % a["id"])
            try:
                with zipfile.ZipFile(io.BytesIO(roh)) as z:
                    xmls = [n for n in z.namelist() if n.lower().endswith(".xml")]
                    if not xmls:
                        raise WacklerFehler("Artefakt %s ohne XML-Datei" % a["name"])
                    for n in xmls:
                        wurzel = ET.fromstring(z.read(n))  # noqa: S314 - JUnit-Artefakt der eigenen GitHub-Actions-Testlaeufe
                        for tc in wurzel.iter("testcase"):
                            schl = (*_junit_modul(tc.get("classname")), tc.get("name") or "")
                            ok = not any(tc.find(t) is not None for t in ("failure", "error", "skipped"))
                            if faelle.get(schl) != "nicht":
                                faelle[schl] = "bestanden" if ok else "nicht"
            except (zipfile.BadZipFile, ET.ParseError) as exc:
                raise WacklerFehler("Artefakt %s (Lauf %d) unbrauchbar: %s" % (a["name"], run_id, exc)) from exc
        erwartet = len({j.get("name") for j in _jobs(ctx, einheit) if _hat_testlauf(j)})
        ctx.junit[run_id] = (faelle, len(je_name) >= erwartet)
    except GhFehler as exc:
        if exc.status not in ABGELAUFEN:
            raise
        ctx.junit[run_id] = None
    return ctx.junit[run_id]


def stufe_lesen(ctx, einheit):
    """(art, ausgelassen) aus dem Log des ersten Jobs mit Testlauf-Schritt (Teil-Job oder Ein-Job-Aufbau) oder None."""
    for j in _jobs(ctx, einheit):
        if _hat_testlauf(j):
            log = _log(ctx, j["id"])
            if log is None:
                return ("log", j, einheit)
            for zeile in log.splitlines():
                if STUFE_VOLL.search(zeile):
                    return ("voll", frozenset())
                m = STUFE_LEICHT.search(zeile)
                if m:
                    return ("leicht", frozenset(x.strip() for x in m.group(2).split(",") if x.strip()))
            return None
    return None


def _junit_id(schluessel):
    """JUnit-Schluessel (modul, klasse, name) in die Form pfad::[Klasse::]name[param]."""
    modul, klasse, name = schluessel
    return modul.replace(".", "/") + ".py" + "".join("::" + k for k in klasse.split(".") if k) + "::" + name


def _name_ueber_junit(junit, roh):
    """(id, schluessel, eindeutig) der LAENGSTEN JUnit-ID, mit der roh beginnt und auf die " - " oder das Ende folgt (nie
    geraten), sonst None. eindeutig ist falsch, wenn die Zeile nach der ID noch eine Stelle " - " hat, vor der sie auf "]"
    endet und mit derselben Basis "pfad::name[" beginnt: dann koennte die Zeile eine laengere Parameter-Kennung desselben
    Tests meinen, die dieses JUnit nicht fuehrt (die Testsammlung des gruenen Laufs kann abweichen)."""
    beste = None
    for schl in junit:
        i = _junit_id(schl)
        if (roh == i or roh.startswith(i + " - ")) and (beste is None or len(i) > len(beste[0])):
            beste = (i, schl)
    if beste is None:
        return None
    i = beste[0]
    basis = i.partition("[")[0] + "["
    eindeutig = True
    if "[" in i:
        p = roh.find(" - ", len(i) + 1)
        while p != -1:
            if roh[:p].endswith("]") and roh.startswith(basis):
                eindeutig = False
                break
            p = roh.find(" - ", p + 1)
        if eindeutig and roh != i and roh.endswith("]") and roh.startswith(basis):
            eindeutig = False             # auch das Zeilenende ist eine moegliche Endstelle einer laengeren Kennung
    return (i, beste[1], eindeutig)


def gegenprobe(ctx, r, name, roh, gs):
    """("junit", weg, testname) | ("verdacht",) | ("unbestaetigt", grund).
    name = nur Anzeigename aus dem Protokoll; bestaetigt wird nur ein Name, den das lesbare JUnit selbst liefert."""
    datei = name.split("::")[0].split("[")[0]
    lesbar = False
    grund = UNBESTAETIGT_JUNIT
    for weg, g in gs:
        # Artefakte tragen nur die Lauf-ID (workflow_run.id), keine Versuchsnummer: alle Versuche teilen sie. Eine sichere
        # Zuordnung gibt es nur, wenn der gruene Versuch der letzte des Laufs ist; sonst gilt das JUnit als nicht lesbar.
        gelesen = None if (_zu_alt(ctx, g) or not g.get("letzter")) else junit_lesen(ctx, g)
        if gelesen is None:
            continue
        junit, vollstaendig = gelesen
        treffer = _name_ueber_junit(junit, roh)
        if treffer is None and not vollstaendig:
            continue                      # Teil-Datei fehlt: Fehlen belegt nichts, wie "JUnit nicht lesbar"
        lesbar = True
        if treffer is not None and not treffer[2]:
            grund = UNBESTAETIGT_MEHRDEUTIG
        elif treffer is not None and junit[treffer[1]] == "bestanden":
            return ("junit", weg, treffer[0])
    if lesbar:
        return ("unbestaetigt", grund)
    g = gs[0][1]
    sr, sg = stufe_lesen(ctx, r), stufe_lesen(ctx, g)
    for s in (sr, sg):
        if s is not None and s[0] == "log":
            return (_log_grund(ctx, s[1]), s[1], s[2])
    if sr is not None and sr == sg and datei not in sr[1]:
        return ("verdacht",)
    return ("unbestaetigt", "JUnit nicht lesbar, Teststufe nicht gleich oder nicht lesbar oder Datei ausgelassen")


# --- Ablauf und Ausgabe ------------------------------------------------------------------------------------
def _zeit_lesen(text):
    """Geparste UTC-Zeit oder None (Zeiten werden nie als Text verglichen)."""
    if not isinstance(text, str) or not text:
        return None
    try:
        t = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def _gedaechtnis_lesen(pfad):
    """Das Gedaechtnis aus `--gedaechtnis` (genau das Objekt von worker_ablage.gedaechtnis_export) oder leer."""
    leer = {"laeufe": [], "tests": [], "fixes": [], "abschluesse": []}
    if pfad is None:
        return leer
    try:
        daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WacklerFehler("--gedaechtnis %s unlesbar: %s" % (pfad, exc)) from exc
    if not isinstance(daten, dict) or any(not isinstance(daten.get(k, []), list) for k in leer):
        raise WacklerFehler("--gedaechtnis %s: Objekt mit den Listen %s erwartet" % (pfad, ", ".join(leer)))
    return {k: daten.get(k, []) for k in leer}


def _ziel_m(p):
    """M = max(20, ceil(ln(0,05)/ln(1-p))); p >= 1 (immer rot): Untergrenze."""
    if p >= 1:
        return M_MINDEST
    return max(M_MINDEST, math.ceil(math.log(IRRTUM) / math.log(1 - p)))


def _enthaelt(ctx, fix_commit, sha):
    """True = der Stand `sha` enthaelt den Fix (ahead/identical), False = nicht (behind/diverged), None = nicht bestimmbar
    (gh-Fehler wie 404 oder unbekannter Status); nie still als gruen oder rot gezaehlt.

    `fall-fix` nimmt auch Commits aus dem Repo des Skripts an: bei 404 ("Not Found", gemessen) derselbe Vergleich
    dort (`{owner}/{repo}`), ausser das Ticket-Repo hat den Fix schon verglichen und kennt ihn damit."""
    schluessel = (fix_commit, sha)
    if schluessel not in ctx.vergleiche:
        pfad = "compare/%s...%s" % (fix_commit, sha)
        try:
            status = ctx.api(pfad, "--jq", ".status").strip()
        except GhFehler as exc:
            status = None
            bekannt = any(f == fix_commit and wert is not None for (f, _), wert in ctx.vergleiche.items())
            if exc.status == 404 and not bekannt:
                try:
                    status = ctx.lesen(ctx.gh, "api", "repos/{owner}/{repo}/" + pfad, "--jq", ".status").strip()
                except GhFehler:
                    status = None
        ctx.vergleiche[schluessel] = (True if status in ("ahead", "identical")
                                      else False if status in ("behind", "diverged") else None)
    return ctx.vergleiche[schluessel]


def verdacht_pruefen(laeufe, tests, fixes, abschluesse):
    """W13 E4: (verdacht, dauerhaft) je Test ueber ALLE gespeicherten Versuche, nach der Abschluss-Grenze G(T).

    laeufe {(lauf_id, versuch): Zeile}; tests [Zeile]. Ein Test mit Fix-Zeitpunkt erzeugt nie einen Verdacht."""
    mit_fix = {f.get("test") for f in fixes}
    grenzen = {}
    for a in abschluesse:
        t = _zeit_lesen(a.get("abgeschlossen"))
        if t is not None:
            grenzen[a["test"]] = max(grenzen.get(a["test"], t), t)
    gruen = [(_zeit_lesen(z.get("zeit")), z) for z in laeufe.values() if z.get("ergebnis") == "success"]

    def gruen_nach(grenze):
        """Gruene Gegenstuecke zaehlen wie die roten Beobachtungen nur NACH G(T)."""
        sel = [z for dt, z in gruen if grenze is None or (dt is not None and dt > grenze)]
        return {z.get("baum") or z.get("head_sha") for z in sel}, {z["lauf_id"] for z in sel}
    je_test = {}
    for t in tests:
        if t.get("ergebnis") == "rot" and t["test"] not in mit_fix:
            z = laeufe.get((t["lauf_id"], t["versuch"]))
            dt = _zeit_lesen(z.get("zeit")) if z else None
            if dt is not None and (t["test"] not in grenzen or dt > grenzen[t["test"]]):
                je_test.setdefault(t["test"], []).append((dt, z, t))
    verdacht, dauerhaft = [], []
    for name, rot in sorted(je_test.items()):
        gruen_baeume, gruen_laeufe = gruen_nach(grenzen.get(name))
        einzige = [(dt, z) for dt, z, t in rot if t.get("einziger")
                   and (z.get("baum") or z.get("head_sha")) not in gruen_baeume and z["lauf_id"] not in gruen_laeufe]
        erste = {}                        # je Baum nur die ERSTE Rot-Beobachtung: Retries ueber Mitternacht zaehlen nie mit
        for dt, z in einzige:
            b = z.get("baum") or z.get("head_sha")
            erste[b] = min(erste.get(b, dt), dt)
        baeume = set(erste)
        tage = {dt.astimezone(datetime.timezone.utc).date() for dt in erste.values()}
        if len(baeume) < VERDACHT_BAEUME or len(tage) < VERDACHT_TAGE:
            continue
        erstes, letztes = min(dt for dt, _, _ in rot), max(dt for dt, _, _ in rot)
        nenner = 0
        for z in laeufe.values():       # Nenner: Versuche zwischen erstem und letztem Rot NACH der Grenze (erstes = min rot)
            dt = _zeit_lesen(z.get("zeit"))
            if z.get("ergebnis") in ZAEHLT and dt is not None and erstes <= dt <= letztes:
                nenner += 1
        anteil = len({(z["lauf_id"], z["versuch"]) for _, z, _ in rot}) / nenner
        zuletzt = max(rot, key=lambda r: r[0])[1].get("zeit")
        e = {"nr": NR_TEST, "grund": "wackler-verdacht", "detail": name, "baeume": len(baeume), "tage": len(tage),
             "rot_anteil": anteil, "laeufe": sorted({z["lauf_id"] for _, z in einzige}), "zuletzt": zuletzt,
             "beleg": "wiederholung", "bestaetigung": "wiederholung"}
        (verdacht if anteil < ROT_ANTEIL_MAX else dauerhaft).append(e)
    verdacht.sort(key=lambda e: (-e["baeume"], e["detail"]))
    return verdacht, dauerhaft


def nachmessen(ctx, laeufe, tests, fixes):
    """W13 E5: (nachmessung, rueckfaelle, neue_gruen_zeilen) je Test mit Fix-Zeitpunkt.

    Ein Lauf zaehlt nur, wenn seine Zeit nach dem Fix-Zeitpunkt liegt UND der Fix-Commit im geprueften Stand enthalten ist
    (gh compare). Nicht bestimmbar: weder gruen noch Rueckfall, laut unter `nicht_zugeordnet`."""
    nachmessung, rueckfaelle, neue_gruen = [], [], []
    listing = {(u["run"], u["attempt"]): u for u in ctx.einheiten}
    for fix in sorted(fixes, key=lambda f: f["test"]):
        name, commit = fix["test"], fix["fix_commit"]
        fix_dt = _zeit_lesen(fix.get("fix_zeit"))
        if fix_dt is None:
            raise WacklerFehler("Fix von %s: Zeitpunkt %r nicht lesbar" % (name, fix.get("fix_zeit")))
        nicht_zugeordnet = set()
        rote = sorted(((_zeit_lesen(laeufe[(t["lauf_id"], t["versuch"])].get("zeit")), t["lauf_id"], t["versuch"])
                       for t in tests if t["test"] == name and t["ergebnis"] == "rot"
                       and (t["lauf_id"], t["versuch"]) in laeufe), key=lambda r: (r[0] is None, r[0], r[1], r[2]))
        rueckfall = None
        for dt, run, versuch in rote:
            if dt is None or dt <= fix_dt:
                continue
            drin = _enthaelt(ctx, commit, laeufe[(run, versuch)].get("head_sha"))
            if drin is None:
                nicht_zugeordnet.add(run)
            elif drin:
                rueckfall = (dt, run, versuch)
        grenze = rueckfall[0] if rueckfall else fix_dt
        # Rot-Anteil p im Beobachtungszeitraum: erstes Rot bis Fix-Zeitpunkt.
        vor = [r[0] for r in rote if r[0] is not None and r[0] <= fix_dt]
        p = None
        if vor:
            versuche = [z for z in laeufe.values() if z.get("ergebnis") in ZAEHLT
                        and _zeit_lesen(z.get("zeit")) is not None and min(vor) <= _zeit_lesen(z["zeit"]) <= fix_dt]
            p = len(vor) / len(versuche)
        else:
            ctx.warne("%s: Rot-Anteil vor dem Fix unbekannt (kein gespeicherter roter Lauf), Ziel M nicht berechenbar" % name)
        ziel = _ziel_m(p) if p is not None else None
        gespeichert = {(t["lauf_id"], t["versuch"]) for t in tests if t["test"] == name and t["ergebnis"] == "gruen"}
        kandidaten = []
        for key, z in laeufe.items():
            dt = _zeit_lesen(z.get("zeit"))
            if z.get("ergebnis") == "success" and dt is not None and dt > grenze:
                kandidaten.append((dt, key))
        kandidaten.sort(reverse=True)
        n = 0
        bestaetigt_ab = None
        gezaehlt_baeume = set()          # Plan-Pipeline-Wert: hoechstens EIN gruener Versuch je Git-Baum
        for dt, key in kandidaten:
            if ziel is not None and n >= ziel:
                break
            baum = laeufe[key].get("baum") or laeufe[key].get("head_sha")
            if baum in gezaehlt_baeume:
                continue
            drin = _enthaelt(ctx, commit, laeufe[key].get("head_sha"))
            if drin is None:
                nicht_zugeordnet.add(key[0])
                continue
            if not drin:
                continue
            if key in gespeichert:
                gezaehlt_baeume.add(baum)
                n += 1
                if ziel is not None and n >= ziel:
                    bestaetigt_ab = laeufe[key].get("zeit")
                continue
            einheit = listing.get(key)
            if einheit is None or not einheit.get("letzter") or _zu_alt(ctx, einheit):
                continue
            gelesen = junit_lesen(ctx, einheit)
            if gelesen is None:
                continue
            junit, vollstaendig = gelesen
            if vollstaendig and any(_junit_id(s) == name and v == "bestanden" for s, v in junit.items()):
                gezaehlt_baeume.add(baum)
                n += 1
                if ziel is not None and n >= ziel:
                    bestaetigt_ab = laeufe[key].get("zeit")
                neue_gruen.append({"test": name, "lauf_id": key[0], "versuch": key[1], "ergebnis": "gruen",
                                   "quelle": "junit", "einziger": False})
        # Ein roter Lauf mit enthaltenem Fix bleibt Rueckfall, bis nach ihm M gruene Laeufe gezaehlt sind (Zaehlung ab Rueckfall).
        stand = "bestaetigt" if ziel is not None and n >= ziel else "rueckfall" if rueckfall else "beobachtet"
        nachmessung.append({"test": name, "fix_zeit": fix.get("fix_zeit"), "fix_commit": commit, "gruen": n,
                            "ziel": ziel, "rot_anteil": p, "nicht_zugeordnet": sorted(nicht_zugeordnet), "stand": stand,
                            "rueckfall_am": laeufe[(rueckfall[1], rueckfall[2])].get("zeit") if rueckfall else None,
                            "bestaetigt_ab": bestaetigt_ab if rueckfall else None})
        if stand == "rueckfall":
            dt, run, versuch = rueckfall
            rueckfaelle.append({"nr": NR_TEST, "grund": "wackler-rueckfall", "detail": name, "fix_commit": commit,
                                "rueckfall_am": laeufe[(run, versuch)].get("zeit"), "lauf": run})
    return nachmessung, rueckfaelle, neue_gruen


def fix_vorschlaege(ctx, namen, laeufe, tests):
    """W13 E5: je Test ohne Fix der erste Commit auf main nach dem letzten roten Lauf, dessen Nachricht den VOLLSTAENDIGEN
    Testfunktionsnamen nennt. Nur Vorschlag; setzt nie selbst eine Nachmessung."""
    if not namen:
        return []
    text = ctx.api("commits?sha=main", "--paginate")
    commits, dec, i = [], json.JSONDecoder(), 0
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            break
        try:
            seite, i = dec.raw_decode(text, i)
        except ValueError as exc:
            raise WacklerFehler("commits?sha=main: Antwort kein JSON: %s" % exc) from exc
        commits += seite if isinstance(seite, list) else [seite]
    ergebnis = []
    for name in sorted(namen):
        zeiten = [_zeit_lesen(laeufe[(t["lauf_id"], t["versuch"])].get("zeit")) for t in tests
                  if t["test"] == name and t["ergebnis"] == "rot" and (t["lauf_id"], t["versuch"]) in laeufe]
        letzte = max((z for z in zeiten if z is not None), default=None)
        if letzte is None:
            continue
        funktion = name.split("::")[-1].split("[")[0]
        muster = re.compile(r"(?<![\w])" + re.escape(funktion) + r"(?![\w])")
        passend = []
        for c in commits:
            info = c.get("commit") or {}
            dt = _zeit_lesen((info.get("committer") or {}).get("date"))
            if dt is not None and dt > letzte and muster.search(info.get("message") or ""):
                passend.append((dt, c))
        if passend:
            dt, c = min(passend, key=lambda x: x[0])
            ergebnis.append({"test": name, "commit": c["sha"], "zeit": c["commit"]["committer"]["date"],
                             "nachricht": c["commit"]["message"]})
    return ergebnis


def auswerten(tage, heute, gh, gh_bin, fortschritt=None, gedaechtnis=None):
    """Das JSON-Objekt der Auswertung; wirft WacklerFehler bei Lauf-Fehler. `gedaechtnis`: Objekt von gedaechtnis_export."""
    if not isinstance(heute, datetime.datetime):
        heute = datetime.datetime(heute.year, heute.month, heute.day, tzinfo=datetime.timezone.utc)
    bis = heute.astimezone(datetime.timezone.utc)
    von = bis - datetime.timedelta(days=tage)
    ctx = _Lauf(gh, gh_bin, fortschritt)
    ctx.bis = bis
    gedaechtnis = gedaechtnis or {"laeufe": [], "tests": [], "fixes": [], "abschluesse": []}
    ctx.bekannt = {(z["lauf_id"], z["versuch"]): z for z in gedaechtnis["laeufe"]}
    for z in gedaechtnis["laeufe"]:
        if z.get("head_sha") and z.get("baum"):
            ctx.baeume.setdefault(z["head_sha"], z["baum"])
    try:
        return _auswerten(ctx, tage, von, bis, gedaechtnis)
    except GhFehler as exc:
        raise WacklerFehler(exc.text) from exc


def _junit_schluessel(junit, name):
    """Der JUnit-Schluessel (modul, klasse, name) zur Test-ID `name` oder None."""
    return next((s for s in junit if _junit_id(s) == name), None)


def _auswerten(ctx, tage, von, bis, gedaechtnis):
    laeufe = laeufe_holen(ctx, von, bis)
    gruen = sum(1 for e in laeufe if e.get("conclusion") == "success")
    rot = sum(1 for e in laeufe if e.get("conclusion") == "failure")
    kandidaten, ohne = wechsel_finden(ctx, laeufe)
    # Schon gespeicherte Versuche im Fenster: ihre Eintraege zaehlen unveraendert mit, sie werden nicht neu klassifiziert.
    for u in ctx.einheiten:
        for e in (ctx.bekannt.get((u["run"], u["attempt"])) or {}).get("eintraege") or []:
            if not isinstance(e, dict) or not {"nr", "grund", "detail", "zeit"} <= e.keys():
                raise WacklerFehler("Gedächtnis: Eintrag von Lauf %d/%d unbrauchbar: %r" % (u["run"], u["attempt"], e))
            ctx.uebersprungen.append(e)
            # Einschraenkungen (nicht ausgewertete Jobs, Warnungen) des gespeicherten Versuchs wiederherstellen.
            if e.get("_job") is not None:
                ctx.nicht_ausgewertet.setdefault(e["_job"][0], set()).add(e["_job"][1])
            if e.get("_warnung") and {"text": e["_warnung"]} not in ctx.warnungen:
                ctx.warne(e["_warnung"])
    zu_tun = {key: (k["r"], k["gs"]) for key, k in kandidaten.items()}
    for u in ctx.einheiten:
        if u["conclusion"] == "failure":
            zu_tun.setdefault((u["run"], u["attempt"]), (u, None))
    wackler, ergebnisse, neue_gruen = {}, {}, {}
    gruen_belegt = {(t["test"], t["lauf_id"], t["versuch"]): True for t in gedaechtnis["tests"]
                    if t.get("ergebnis") == "gruen" and t.get("quelle") == "junit"}

    def urteilen(r, name, roh, gs):
        urteil = gegenprobe(ctx, r, name, roh, gs)
        if urteil[0] == "junit":
            beleg_name = urteil[2]    # Name aus dem JUnit (name_quelle "junit"), nicht aus dem Protokoll
            w = wackler.setdefault(beleg_name, {"laeufe": set(), "zuletzt": "", "wege": set()})
            w["laeufe"].add(r["run"])
            w["zuletzt"] = max(w["zuletzt"], r["created"])
            w["wege"].add(urteil[1])
            for weg, g in gs:         # der gruene Beleg gehoert ins Gedaechtnis (nur fuer diesen beobachteten Test)
                gelesen = ctx.junit.get(g["run"])
                if weg == urteil[1] and gelesen and gelesen[1] and gelesen[0].get(_junit_schluessel(gelesen[0], beleg_name)) == "bestanden":
                    neue_gruen[(beleg_name, g["run"], g["attempt"])] = {
                        "test": beleg_name, "lauf_id": g["run"], "versuch": g["attempt"], "ergebnis": "gruen",
                        "quelle": "junit", "einziger": False}
                    break
        elif urteil[0] == "log-serverfehler":
            # Die Gegenprobe ist fuer alle Gegenstuecke offen, auch wenn die Luecke im bekannten Rot liegt.
            # Sonst verhindert ein als bekannt exportiertes Gruen im Folgelauf die erneute Pruefung.
            ctx.vorlaeufig.update((g["run"], g["attempt"]) for _, g in gs)
            _server_luecke(ctx, r, urteil[1], urteil[2], [name])
        elif urteil[0] == "log-unlesbar":
            _, job, einh = urteil
            ctx.nicht_ausgewertet.setdefault(einh["run"], set()).add(job["id"])
            warnung = ("Lauf %d, Job %s: Log der Teststufe nicht mehr lesbar (HTTP 404/410)"
                       % (einh["run"], job.get("name")))
            ctx.eintrag(r, "log-unlesbar", "%s - Stufe-Log von %s (Lauf %d) nicht mehr lesbar"
                        % (name, job.get("name"), einh["run"]), [name], job=[einh["run"], job["id"]], warnung=warnung)
            if (einh["run"], job["id"]) not in ctx.log_gemeldet:
                ctx.log_gemeldet.add((einh["run"], job["id"]))
                ctx.warne(warnung)
        elif urteil[0] == "verdacht":
            ctx.eintrag(r, "verdacht", "%s - Verdacht, Grün nicht belegt (JUnit nicht lesbar, Teststufe beider Läufe gleich)"
                        % name, [name], name_quelle="log")
        else:
            ctx.eintrag(r, "unbestaetigt", "%s - %s" % (name, urteil[1]), [name], name_quelle="log")

    for key, (r, gs) in sorted(zu_tun.items(), key=lambda kv: (kv[1][0]["created"], kv[0])):
        if key in ctx.bekannt:
            # Schon gespeichert: nicht neu klassifiziert (keine Log-/JUnit-Abrufe fuer die Namen), aber die gespeicherten
            # Namen gehen in die Gegenstueck-Pruefung ein, sobald ein NEUER gruener Versuch/Lauf dazukam (sonst schon beurteilt).
            if gs is not None and any((g[1]['run'], g[1]['attempt']) not in ctx.bekannt for g in gs):
                anfang = len(ctx.uebersprungen)
                gespeicherte_roh = ctx.bekannt[key].get("roh") or {}
                for name in ctx.bekannt[key].get("tests") or []:
                    urteilen(r, name, gespeicherte_roh.get(name, name), gs)
                bisher = {(e["nr"], e["grund"], e["detail"]) for e in ctx.uebersprungen[:anfang]}
                ctx.uebersprungen[anfang:] = [e for e in ctx.uebersprungen[anfang:]
                                              if (e["nr"], e["grund"], e["detail"]) not in bisher]
            elif gs is not None:
                # Alle Versuche schon gespeichert: das positive Urteil (Wackler) steht als JUnit-belegte Gruen-Zeile im
                # Gedaechtnis und wird ohne neue Klassifizierung wiederhergestellt (sonst faellt der Wackler beim 2. Lauf weg).
                for name in ctx.bekannt[key].get("tests") or []:
                    for weg, g in gs:
                        if gruen_belegt.get((name, g["run"], g["attempt"])):
                            w = wackler.setdefault(name, {"laeufe": set(), "zuletzt": "", "wege": set()})
                            w["laeufe"].add(r["run"])
                            w["zuletzt"] = max(w["zuletzt"], r["created"])
                            w["wege"].add(weg)
                            break
            continue
        anfang = len(ctx.uebersprungen)
        namen, rohe = [], {}
        for name, roh in klassifizieren(ctx, r):
            namen.append(name)
            rohe[name] = roh
            if gs is None:
                continue                  # rot ohne Gegenstueck: nur klassifiziert (W13 E4), kein Wackler-Urteil
            urteilen(r, name, roh, gs)
        eintraege = ctx.uebersprungen[anfang:]
        art = "test" if namen else next((e["grund"] for e in eintraege), "infrastruktur")
        ergebnisse[key] = (art, [dict(e) for e in eintraege], list(dict.fromkeys(namen)), rohe)
    # Beobachtungen: jeder noch nicht gespeicherte Versuch mit Ausgang success/failure.
    neue_zeilen, neue_tests = [], []
    for u in sorted(ctx.einheiten, key=lambda u: (u["run"], u["attempt"])):
        key = (u["run"], u["attempt"])
        if key in ctx.bekannt:
            continue
        art, eintraege, namen, rohe = ergebnisse.get(key, ("test", [], [], {}))
        neue_zeilen.append({"lauf_id": u["run"], "versuch": u["attempt"], "head_sha": u["sha"],
                            "baum": ctx.baeume.get(u["sha"]), "zeit": u["created"], "ergebnis": u["conclusion"],
                            "art": art, "eintraege": eintraege, "tests": namen, "roh": rohe})
        neue_tests += [{"test": n, "lauf_id": u["run"], "versuch": u["attempt"], "ergebnis": "rot", "quelle": "log",
                        "einziger": len(namen) == 1} for n in namen]
    neue_tests += [neue_gruen[k] for k in sorted(neue_gruen)]
    # W17: unvollstaendige Versuche weder fuer Wiederkehrer/Nachmessung noch als Known-Shortcut verwenden.
    # Bereits gespeicherte Beobachtungen bleiben unveraendert.
    neue_zeilen = [z for z in neue_zeilen if (z["lauf_id"], z["versuch"]) not in ctx.vorlaeufig]
    neue_tests = [z for z in neue_tests if (z["lauf_id"], z["versuch"]) not in ctx.vorlaeufig]
    # Gesamtbild = Gedaechtnis plus neue Zeilen (je Versuch eine Zeile).
    alle_laeufe = {k: dict(z) for k, z in ctx.bekannt.items()}
    alle_laeufe.update({(z["lauf_id"], z["versuch"]): z for z in neue_zeilen})
    alle_tests = {(t["test"], t["lauf_id"], t["versuch"]): t for t in gedaechtnis["tests"]}
    for t in neue_tests:
        alle_tests.setdefault((t["test"], t["lauf_id"], t["versuch"]), t)
    fixes = gedaechtnis["fixes"]
    verdacht, dauerhaft = verdacht_pruefen(alle_laeufe, list(alle_tests.values()), fixes, gedaechtnis["abschluesse"])
    nachmessung, rueckfaelle, nachmess_gruen = nachmessen(ctx, alle_laeufe, list(alle_tests.values()), fixes)
    neue_tests += nachmess_gruen
    melden = [{"nr": NR_TEST, "grund": "wackler", "detail": n, "haeufigkeit": len(w["laeufe"]),
               "laeufe": sorted(w["laeufe"]), "zuletzt": w["zuletzt"],
               "beleg": "beides" if len(w["wege"]) > 1 else next(iter(w["wege"])), "bestaetigung": "junit"}
              for n, w in sorted(wackler.items(), key=lambda kv: (-len(kv[1]["laeufe"]), kv[0]))]
    wackler_zahl = len(melden)
    mit_fix = {f["test"] for f in fixes}
    vorschlag = fix_vorschlaege(
        ctx, {m["detail"] for m in [*melden, *verdacht] if m["detail"] not in mit_fix}, alle_laeufe,
        list(alle_tests.values()))
    for d in dauerhaft:
        ctx.uebersprungen.append({"nr": NR_TEST, "grund": "dauerhaft-rot", "zeit": d["zuletzt"] or "",
                                  "detail": "%s - dauerhaft rot (Rot-Anteil %.0f %%, kein Wackler)"
                                            % (d["detail"], d["rot_anteil"] * 100), "lauf_url": ""})
    melden = rueckfaelle + melden + verdacht
    uebersprungen = sorted(({k: v for k, v in e.items() if not k.startswith("_")} for e in ctx.uebersprungen),
                           key=lambda e: (e["zeit"], e["nr"], e["grund"], e["detail"]))

    def zahl(grund):
        return sum(1 for e in uebersprungen if e["grund"] == grund)
    return {
        "routine": "wackler",
        "eingeschraenkt": [{"quelle": "CI-Logs", "grund": "Lauf %s: Auswertung übersprungen" % run,
                            "auswirkung": "%d Jobs nicht ausgewertet" % len(jobs)}
                           for run, jobs in sorted(ctx.nicht_ausgewertet.items())],
        "fenster": {"von": _zeit(von), "bis": _zeit(bis), "tage": tage},
        "nur_pruefen": False,
        "zaehlung": {"laeufe_gruen": gruen, "laeufe_rot": rot, "wechsel": len(kandidaten),
                     "wackler_tests": wackler_zahl, "infrastruktur": zahl("infrastruktur"),
                     "massstab": zahl("massstab"), "umgebung": zahl("umgebung"), "verdacht": zahl("verdacht"),
                     "unbestaetigt": zahl("unbestaetigt"), "log_unlesbar": zahl("log-unlesbar"),
                     "log_serverfehler": zahl("log-serverfehler"),
                     "unbenannt": zahl("unbenannt"), "rot_ohne_gegenstueck": ohne,
                     "wackler_verdacht": len(verdacht), "dauerhaft_rot": len(dauerhaft),
                     "nachmessung": {s: sum(1 for n in nachmessung if n["stand"] == s)
                                     for s in ("beobachtet", "bestaetigt", "rueckfall")},
                     "rueckfall": len(rueckfaelle)},
        "geraeumt": [], "uebersprungen": uebersprungen, "melden": melden, "warnungen": ctx.warnungen,
        "nachmessung": nachmessung, "fix_vorschlaege": vorschlag,
        "beobachtungen": {"laeufe": neue_zeilen, "tests": neue_tests},
    }


def klartext(b):
    f, z = b["fenster"], b["zaehlung"]
    zeilen = ["Wackler-Tracker%s: Fenster %s bis %s (%d Tage)" % (" (nur pruefen)" if b["nur_pruefen"] else "",
                                                                  f["von"], f["bis"], f["tage"]),
              "Laeufe: %d gruen, %d rot; Wechsel (rot und gruen im selben Stand): %d; rot ohne Gegenstueck: %d"
              % (z["laeufe_gruen"], z["laeufe_rot"], z["wechsel"], z["rot_ohne_gegenstueck"])]
    wackler = [m for m in b["melden"] if m["grund"] == "wackler"]
    if wackler:
        zeilen.append("Wackler (JUnit des gruenen Laufs belegt den Test als bestanden):")
        for m in wackler:
            zeilen.append("  %s - %dx rot, Laeufe %s, zuletzt %s, Beleg %s"
                          % (m["detail"], m["haeufigkeit"], ", ".join(str(x) for x in m["laeufe"]), m["zuletzt"], m["beleg"]))
    else:
        zeilen.append("Wackler: keine")
    rueck = [m for m in b["melden"] if m["grund"] == "wackler-rueckfall"]
    if rueck:
        zeilen.append("Rückfall nach Fix (Fix wirkt nicht):")
        zeilen += ["  %s - Fix %s, Rückfall am %s, Lauf %s" % (m["detail"], str(m["fix_commit"])[:9], m["rueckfall_am"], m["lauf"])
                   for m in rueck]
    wied = [m for m in b["melden"] if m["grund"] == "wackler-verdacht"]
    if wied:
        zeilen.append("Verdacht, wiederholt rot (kein bestätigter Wackler, Grün nicht belegt):")
        zeilen += ["  %s - %d Bäume an %d Tagen, Rot-Anteil %.0f %%, Läufe %s, zuletzt %s"
                   % (m["detail"], m["baeume"], m["tage"], m["rot_anteil"] * 100, ", ".join(str(x) for x in m["laeufe"]),
                      m["zuletzt"]) for m in wied]
    for n in b.get("nachmessung", []):
        ziel = "?" if n["ziel"] is None else n["ziel"]
        if n["stand"] == "rueckfall":
            zeilen.append("Nachmessung %s: Rückfall am %s, seit Rückfall %d von %s grün, noch nicht bestätigt"
                          % (n["test"], n["rueckfall_am"], n["gruen"], ziel))
        elif n["stand"] == "bestaetigt":
            zeilen.append("Nachmessung %s: seit Fix %d von %s grün, bestätigt (nichts wird automatisch geschlossen; "
                          "bitte `fall-erledigt`)" % (n["test"], n["gruen"], ziel))
        else:
            zeilen.append("Nachmessung %s: seit Fix %d von %s grün, noch nicht bestätigt (Rot-Anteil p=%s)"
                          % (n["test"], n["gruen"], ziel, "unbekannt" if n["rot_anteil"] is None else "%.3f" % n["rot_anteil"]))
        if n["stand"] != "rueckfall" and n.get("rueckfall_am"):
            zeilen.append("  Rückfall am %s, seither %s" % (n["rueckfall_am"], "bestätigt ab %s" % n["bestaetigt_ab"]
                          if n["stand"] == "bestaetigt" else "%d von %s grün, noch nicht bestätigt" % (n["gruen"], ziel)))
        if n["nicht_zugeordnet"]:
            zeilen.append("  %d Läufe ohne belegbare Zuordnung zum Fix (nicht zugeordnet): %s"
                          % (len(n["nicht_zugeordnet"]), ", ".join(str(x) for x in n["nicht_zugeordnet"])))
    for v in b.get("fix_vorschlaege", []):
        zeilen.append("Vorschlag Fix für %s: Commit %s (%s) - nur auf Dein Wort mit `fall-fix` setzen"
                      % (v["test"], str(v["commit"])[:9], v["zeit"]))
    verdacht = [e for e in b["uebersprungen"] if e["grund"] == "verdacht"]
    if verdacht:
        zeilen.append("Verdacht, Grün nicht belegt (kein Wackler):")
        zeilen += ["  Lauf %s: %s" % (e["nr"], e["detail"]) for e in verdacht]
    rest = {}
    for e in b["uebersprungen"]:
        if e["grund"] != "verdacht":
            rest.setdefault(e["grund"], []).append(e)
    for grund, liste in rest.items():
        zeilen.append("%s (%d):" % (grund, len(liste)))
        zeilen += ["  Lauf %s: %s" % (e["nr"], e["detail"]) for e in liste]
    for w in b["warnungen"]:
        zeilen.append("WARNUNG: " + w["text"])
    return "\n".join(zeilen)


def main(argv=None, gh=None, gh_bin=None, jetzt=None):
    ap = argparse.ArgumentParser(description="Worker-Routine wackler: wackelnde Tests im Workflow ks-tests-pc finden.")
    ap.add_argument("--tage", type=int, default=TAGE_STANDARD, help="Fenster in Tagen (Standard %d)" % TAGE_STANDARD)
    ap.add_argument("--json", action="store_true", help="genau ein JSON-Objekt auf stdout")
    ap.add_argument("--nur-pruefen", action="store_true", help="wird angenommen, aendert nichts (nur lesend)")
    ap.add_argument("--gedaechtnis", metavar="DATEI",
                    help="JSON des Starters (worker_ablage.gedaechtnis_export); das Skript liest nur, schreibt nichts")
    args = ap.parse_args(argv)
    if args.tage < 1:
        ap.error("--tage muss mindestens 1 sein")
    jetzt = jetzt or datetime.datetime.now(datetime.timezone.utc)
    try:
        bericht = auswerten(args.tage, jetzt, gh or gh_standard, gh_bin or gh_bin_standard,
                            fortschritt=lambda text: print(text, file=sys.stderr, flush=True),
                            gedaechtnis=_gedaechtnis_lesen(args.gedaechtnis))
    except WacklerFehler as exc:
        print("ABBRUCH: " + re.sub(r"^ABBRUCH: ", "", str(exc)), file=sys.stderr)
        return 1
    bericht["nur_pruefen"] = bool(args.nur_pruefen)
    print(json.dumps(bericht, ensure_ascii=False) if args.json else klartext(bericht))
    return 0


if __name__ == "__main__":
    for _strom in (sys.stdout, sys.stderr):
        if hasattr(_strom, "reconfigure"):
            _strom.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
