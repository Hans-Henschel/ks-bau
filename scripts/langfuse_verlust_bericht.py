#!/usr/bin/env python3
"""Langfuse-Verlust-Bericht (W-LANGFUSE-LAST-1, S2) — nur lesend.

Zeigt, ob Spuren auf dem Weg Sammel-Dienst -> Langfuse verloren gehen, und
sammelt die Last-Werte fuer die Beispiele (RAM, ClickHouse, Platte, aktive Sets).
Schreibt NICHTS nach Langfuse/Prometheus; einzige Ausgabe: Markdown-Bericht in
`_runtime/` (und optional die Start-Stand-Datei fuer den Platten-Zuwachs).
Fehlende Quelle -> "nicht messbar" mit Ursache, nie 0. Kein Sampling (K108); einzige benannte Ausnahme ist der
Filter in ERLAUBTE_AUSNAHME.

Benannte Werte (Wert · Quelle · Folge):
- STEP_S = 60 · Prometheus scrapt alle 15 s (tools/monitoring/prometheus/prometheus.yml.vorlage);
  60 s haelt 24 h bei 1440 Punkten · gleichzeitig Aufloesung der Luecken-/Reset-Erkennung.
- PROM_MAX_PUNKTE = 10000 · Prometheus lehnt query_range ab 11000 Punkten je Serie ab
  (Prometheus-Doku) · Fenster werden in Stuecke zerlegt.
- LUECKE_FAKTOR = 3 · Abstand > 3*STEP_S zwischen zwei Messpunkten gilt als Luecke
  ("Zaehler fehlt") · Neustart-Erkennung nutzt 2*STEP_S Toleranz auf otelcol_process_uptime.
- MITSCHRIFT_VORLAUF_S = 600 · feste Regel der S0-Diagnose plan/_runtime/W-LANGFUSE-LAST-1-S0_diagnose.md
  (Regel fuer S2: Fenster [Datei-Zeit - 10 min, Datei-Zeit]) · gilt NUR fuer die Geschwister-Suche; laengere
  Huellen werden ueber ihre Ueberlappung (Start/Ende) erfasst, nicht ueber dieses Fenster.
- TEST_WELLEN / TEST_PRAEFIX = Wellen-Kennungen klar erkennbarer Test-Mitschriften · S0-Diagnose
  (W-LANGSTACK-ZUORDNUNG-1 sendet nie; Praefix TEST- fuer Test-Wellen) · nur sie duerfen ohne Zaehler "b" werden.
- HUELLEN_VORLAUF_S = 7200 · Messung Audit R2 (events_core, 7 Tage, anlass=pruefung, 528 Huellen):
  p99 1873 s, Maximum 5828 s (Huelle 94fc979c789c) · Maximum + ca. 20 % Puffer = 2 h · Huellen werden ab
  Fenster-Beginn minus 2 h geholt, damit auch die laengste Huelle einer Mitschrift am Fensteranfang im Abruf ist;
  Folge: etwas mehr Abfrage. Eine Huelle ohne Ende (offen) zaehlt hoechstens HUELLEN_VORLAUF_S ab ihrem Start
  und nie ueber das Fenster-Ende hinaus als Ueberlappung.
- GRAPH_TEST_WELLEN = ("W-ECHT-E4",) · S0-Diagnose ("W-ECHT-E4-Problem": Test-Welle mit echt klingendem Namen) ·
  erklaert E4-Abweichungen als Test, zusammen mit TEST_PRAEFIX und TEST_WELLEN.
- VOLUME_PRAEFIX = "ks-langfuse_" · Compose-Projekt ks-langfuse (docker system df -v, Volumes
  ks-langfuse_langfuse_clickhouse_data/_minio_data/...) · die Wegwerf-Projekte ks-langfuse-probe* zaehlen nicht.
- Abdeckung (Plan BAUPLAN_SYS-TELEMETRIE-LANGFUSE-01 :689): der Bericht fuehrt je Lauf-Klasse die gezaehlte Strecke
  und nennt die Blindstelle Huelle -> Sammel-Dienst; "null verlorene Spuren" gilt nur auf den ausgewiesenen Strecken.
- Klasse a (S0-Regel): nur mit Geschwister-Huelle der Welle (Ueberlappung mit dem Zeitfenster; offene Huelle zaehlt)
  UND weniger Huellen der Kennung als erwartet; "belegt" nur, wenn Zaehler refused/send_failed > 0 im Fenster.
  Zaehler-Abdeckung: das GANZE Fenster [Datei-Zeit - 600 s, Datei-Zeit] muss Messpunkte haben, sonst "teilweise".
- BAU_TOLERANZ_S = 5.0 · Messung am echten Bestand (Bau-Bericht-ts gegen Huellen-Ende), siehe
  plan/_runtime/W-LANGFUSE-LAST-1-BAU_bau_bericht.md · Eintrag ohne Huelle im Fenster gilt als Luecke.
- LANGFUSE_SEITE = 1000 / LANGFUSE_MAX_SEITEN = 60 · v2/observations Limit 1000 (spuren_backend.SEITE_LIMIT);
  60 Seiten = 60000 Huellen Obergrenze · wird sie erreicht, meldet der Bericht "abgeschnitten".
- HTTP_TIMEOUT_S = 120 · Langfuse-Abfragen ueber Tage dauern gemessen laenger als 10 s · Folge: Fehler -> "nicht messbar".
- DOCKER_TIMEOUT_S = 60 · einzelne ClickHouse-Abfrage im Container.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lastsicht  # noqa: E402
import spuren_backend  # noqa: E402
import wurzeln  # noqa: E402  (der EINE Wegwerf-Ort: `_runtime/` am Wurzel-Ordner)

_REPO_ROOT = Path(__file__).resolve().parent.parent
#: Der Wegwerf-Ort der eigenen Arbeitskopie. Aus der EINEN Quelle und zur
#: Aufrufzeit gelesen, nicht beim Import eingefroren — Tests biegen `_REPO_ROOT` um.
_RUNTIME_DIR = wurzeln.runtime_pfad(_REPO_ROOT)

TEST_WELLEN = ("W-LANGSTACK-ZUORDNUNG-1",)
TEST_PRAEFIX = "TEST-"
GRAPH_TEST_WELLEN = ("W-ECHT-E4",)
VOLUME_PRAEFIX = "ks-langfuse_"
STEP_S = 60
PROM_MAX_PUNKTE = 10000
LUECKE_FAKTOR = 3
MITSCHRIFT_VORLAUF_S = 600
HUELLEN_VORLAUF_S = 7200
BAU_TOLERANZ_S = 5.0
LANGFUSE_SEITE = 1000
LANGFUSE_MAX_SEITEN = 60
HTTP_TIMEOUT_S = 120
DOCKER_TIMEOUT_S = 60

PROMETHEUS_URL = os.environ.get("KS_PROMETHEUS_URL", "http://127.0.0.1:9090")
CLICKHOUSE_CONTAINER = "ks-langfuse-clickhouse-1"
EXPORTER = "otlphttp/langfuse"
COLLECTOR_KONFIG = _REPO_ROOT / "config" / "otel_collector.yaml"
VERBOTENE_PROZESSOREN = ("filter", "probabilistic_sampler", "tail_sampling")
# Die EINE Ausnahme von K108 (Konzept: keine Spuren-Reduktion aus Kostengruenden).
# Wert: genau dieser Prozessor mit genau dieser Konfiguration (automatisch erlaubte Freigaben).
# Quelle: Hans' Auftrag vom 2026-12-27 (was doppelt oder sinnlos gemessen und protokolliert wird), E8 #3583.
# Folge: jede Abweichung und jeder andere Filter/Sampler bleibt "VERLETZT"; wer die Bedingung in
# config/otel_collector.yaml aendert, muss sie hier bewusst nachziehen. Die Ausnahme gilt nur als ERSTER
# Prozessor der Strecke und genau einmal: ein Prozessor davor koennte decision/source umschreiben.
AUSNAHME_NAME = "filter/auto_freigabe"
ERLAUBTE_AUSNAHME = {
    "error_mode": "ignore",
    "trace_conditions": [('span.name == "claude_code.tool.blocked_on_user" and '
                          'span.attributes["decision"] == "accept" and span.attributes["source"] == "config"')],
}
RAM_ABFRAGE = 'windows_process_working_set_private_bytes{process="vmmemWSL"}'
NICHT_MESSBAR = "nicht messbar"
BEKANNTE_GRENZEN_TITEL = "Bekannte Grenzen (Audit R3, von Hans am 2026-10-24 so freigegeben)"
BEKANNTE_GRENZEN = (
    "Fehlt von zwei Hüllen einer Prüf-Kennung eine und gibt es keine Geschwister-Hülle der Welle, erscheint die "
    "Mitschrift als „nicht gesendet“ (b) statt als Teilverlust.",
    "Liegen alle Messpunkte eines Zählers vor dem Fenster, steht im Bericht 0 statt „nicht messbar“.",
    "Fortgesetzte Graph-Läufe (`--fortsetzen`) zählen als ein Lauf; der Ordner `_runtime/graph_laeufe/` wird nicht gelesen.",
    "Ein `lauf_ende` einer Welle kann den Tod eines zweiten Laufs derselben Welle verdecken.",
    "Drei Tests fragen Docker echt ab (nur lesend), statt eine Attrappe zu benutzen.",
)

_MITSCHRIFT_NAME = re.compile(r"^(?P<welle>.+)_gegencheck_(?P<kennung>[0-9a-f]{12})\.log$")
_VERDIKT_ZEILE = re.compile(r"^\s*\[(?P<platz>[^\]]+)\]\s+(?:Verdikt:\s*(?P<v>GO|NO-GO)|(?P<f>LAUF-FEHLER|UNPARSBAR))")
_ZAEHLER = {
    "accepted": 'otelcol_receiver_accepted_spans{receiver="otlp"}',
    "refused": "otelcol_receiver_refused_spans",
    "sent": 'otelcol_exporter_sent_spans{exporter="%s"}' % EXPORTER,
    "send_failed": 'otelcol_exporter_send_failed_spans{exporter="%s"}' % EXPORTER,
    "enqueue_failed": 'otelcol_exporter_enqueue_failed_spans{exporter="%s"}' % EXPORTER,
}
# Eigener Zaehler des Filters, rein erklaerend: steht NICHT in _ZAEHLER, damit er die uebrigen nie kippt. Gemessen
# 2026-12-27 (eigener Collector v0.158.0): Textformat `..._filter_spans_filtered`, mit dem Accept-Kopf von
# Prometheus 3 `..._filter_spans.filtered`; Label `filter`. Der Ausdruck trifft beide, weil die Schreibweise von der
# Abfrage-Art des Prometheus abhaengt.
_VERWORFEN_ABFRAGE = '{__name__=~"otelcol_processor_filter_spans[._]filtered",filter="%s"}' % AUSNAHME_NAME
_UPTIME = "otelcol_process_uptime"


class QuelleFehler(Exception):
    """Eine Datenquelle ist nicht lesbar; Text = Ursache fuer den Bericht."""


# --------------------------------------------------------------------------- #
# Zeit
# --------------------------------------------------------------------------- #
def parse_zeit(text) -> datetime:
    t = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- #
# Z-A: Prometheus-Zaehler
# --------------------------------------------------------------------------- #
def _prom_get(pfad: str, params: dict) -> dict:
    """Ein Lese-Aufruf an Prometheus. Tests ersetzen diese Funktion."""
    url = PROMETHEUS_URL.rstrip("/") + pfad + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as antwort:  # noqa: S310 - Prometheus-Endpunkt aus eigener Umgebung, Query mit urlencode
            return json.loads(antwort.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise QuelleFehler("Prometheus nicht lesbar (%s)" % type(exc).__name__) from None


def prom_bereich(abfrage: str, von: datetime, bis: datetime, step: int = STEP_S) -> list:
    """Alle Serien einer Abfrage ueber [von, bis] als [(labels, [(t, wert), ...]), ...]."""
    stueck = timedelta(seconds=(PROM_MAX_PUNKTE - 1) * step)
    serien: dict = {}
    a = von
    while a <= bis:
        b = min(a + stueck, bis)
        antwort = _prom_get("/api/v1/query_range", {
            "query": abfrage, "start": a.timestamp(), "end": b.timestamp(), "step": step})
        if antwort.get("status") != "success":
            raise QuelleFehler("Prometheus-Antwort ohne success (%s)" % antwort.get("error", "?"))
        for s in antwort.get("data", {}).get("result", []):
            schluessel = json.dumps(s.get("metric", {}), sort_keys=True)
            punkte = serien.setdefault(schluessel, [])
            for t, v in s.get("values", []):
                try:
                    punkte.append((float(t), float(v)))
                except ValueError:
                    continue
        a = b + timedelta(seconds=step)
    return [(json.loads(k), sorted(set(p))) for k, p in serien.items()]


def segmentiere(zaehler: list, uptime: list, step: int = STEP_S) -> list:
    """Intervalle [(t0, t1, delta, art)] aus einem Zaehler. art: "normal" | "reset" | "luecke".

    Reset: Zaehler faellt ODER Uptime waechst weniger als die Zeitdifferenz (Toleranz 2*step);
    dann zaehlt der neue Wert vom Nullstand an. Luecke (Abstand > LUECKE_FAKTOR*step):
    kein Delta, art "luecke" -> "Zaehler fehlt".
    """
    up = dict(uptime)
    intervalle = []
    for (t0, v0), (t1, v1) in zip(zaehler, zaehler[1:]):
        if t1 - t0 > LUECKE_FAKTOR * step:
            intervalle.append((t0, t1, 0.0, "luecke"))
            continue
        reset = v1 < v0
        if not reset and t0 in up and t1 in up:
            reset = (up[t1] - up[t0]) < (t1 - t0) - 2 * step
        if reset:
            intervalle.append((t0, t1, v1, "reset"))
        else:
            intervalle.append((t0, t1, v1 - v0, "normal"))
    return intervalle


def verworfen_text(von: datetime, bis: datetime, uptime: list, ab: float) -> str:
    """Absichtlich verworfene Menge: "mindestens N" | "nicht messbar (...)".

    Immer nur eine Untergrenze: die Serie entsteht erst beim ersten verworfenen Eintrag, und ueber eine Luecke
    oder einen Neustart wird nichts geschaetzt. Ohne Messpunkt nach `ab` (Fensterbeginn) ist nichts gemessen."""
    try:
        serien = prom_bereich(_VERWORFEN_ABFRAGE, von, bis)
    except QuelleFehler as exc:
        return "%s (%s)" % (NICHT_MESSBAR, exc)
    punkte = sorted({p for _l, pts in serien for p in pts})
    if not any(t > ab for t, _v in punkte):
        return "%s (Zähler ohne Messpunkt im Fenster)" % NICHT_MESSBAR
    summe = sum(d for _a, b, d, art in segmentiere(punkte, uptime) if art == "normal" and b > ab)
    return "mindestens %d" % summe


def zaehler_lesen(von: datetime, bis: datetime, vorlauf_s: int = MITSCHRIFT_VORLAUF_S) -> dict:
    """Z-A. Rueckgabe {"fehler": Ursache} oder {"intervalle": {name: [...]}, "summen": {...}, ...}.

    Gelesen wird ab von - vorlauf_s (damit Mitschrift-Zeitfenster am Fensterrand abgedeckt sind);
    die Summen zaehlen nur Intervalle, die nach `von` enden."""
    von_roh = von
    von = von - timedelta(seconds=vorlauf_s)
    try:
        uptime_serien = prom_bereich(_UPTIME, von, bis)
        if not uptime_serien:
            return {"fehler": "Prometheus kennt die Collector-Zaehler (otelcol_*) nicht — Job 'otelcol' "
                              "noch nicht in der Live-Konfiguration (README: Sammel-Dienst-Zaehler)"}
        uptime = uptime_serien[0][1]
        intervalle: dict = {}
        for name, abfrage in _ZAEHLER.items():
            serien = prom_bereich(abfrage, von, bis)
            if serien:
                punkte = sorted({p for _l, pts in serien for p in pts})
                if len(punkte) < 2:
                    return {"fehler": "Zaehler %s hat im Fenster nur %d Messpunkt(e) (mindestens 2 noetig)"
                                      % (name, len(punkte))}
                intervalle[name] = segmentiere(punkte, uptime)
            else:
                intervalle[name] = None                      # Serie nie angelegt
    except QuelleFehler as exc:
        return {"fehler": str(exc)}
    if intervalle["sent"] is None or intervalle["accepted"] is None:
        return {"fehler": "Zaehler accepted/sent haben im Fenster keine Messpunkte"}
    # Fehler-Zaehler legen sich erst beim ersten Ereignis an: fehlende Serie = 0, solange 'sent' Punkte hat.
    ab = von_roh.timestamp()
    summen = {n: (sum(d for _a, b, d, art in iv if art != "luecke" and b > ab) if iv is not None else 0.0)
              for n, iv in intervalle.items()}
    luecken = [(a, b) for a, b, _d, art in intervalle["sent"] if art == "luecke"]
    resets = [(a, b) for a, b, _d, art in intervalle["sent"] if art == "reset" and b > ab]
    verworfen = verworfen_text(von, bis, uptime, ab)
    return {"intervalle": intervalle, "summen": summen, "luecken": luecken, "resets": resets, "verworfen": verworfen}


def fehler_im_zeitraum(z: dict, a: float, b: float) -> tuple:
    """(status, anzahl) fuer refused+send_failed+enqueue_failed im Zeitraum [a, b] (Epoch-Sekunden).

    status: "ok" (Zaehler decken das GANZE Fenster ab) | "teilweise" (nur ein Teil gemessen, Anzahl = gemessener
    Teil) | "fehlt" (kein Zaehler im Fenster)."""
    if "fehler" in z:
        return "fehlt", 0
    sent = z["intervalle"]["sent"]
    if not sent or sent[-1][1] < a or sent[0][0] > b:
        return "fehlt", 0
    anzahl = 0.0
    for name in ("refused", "send_failed", "enqueue_failed"):
        for t0, t1, d, _art in z["intervalle"][name] or []:
            if t0 <= b and t1 >= a:
                anzahl += d
    voll = sent[0][0] <= a + STEP_S and sent[-1][1] >= b - STEP_S
    for l0, l1 in z["luecken"]:
        if l0 <= b and l1 >= a:
            voll = False
    return ("ok" if voll else "teilweise"), anzahl


# --------------------------------------------------------------------------- #
# Worktrees und lokale Dateien
# --------------------------------------------------------------------------- #
TICKET_DACH = "Bau_System.worktrees"


def _eltern_und_dach() -> tuple:
    """(Elternordner des Hauptordners, Ticket-Dach). Laeuft das Skript aus einem Ticket-Ordner, liegt dieser selbst
    unter dem Dach (alt oder neu): dann ist der Elternordner das Elternteil des Dachs."""
    if _REPO_ROOT.parent.name == TICKET_DACH:
        return _REPO_ROOT.parent.parent, _REPO_ROOT.parent
    neu = wurzeln.neues_dach(wurzeln.CODE_ORDNERNAME)
    if neu is not None and _REPO_ROOT.parent == Path(neu):
        ort = _REPO_ROOT.parent.parent
        return ort, ort / TICKET_DACH
    papier = wurzeln.neues_dach(wurzeln.PAPIER_ORDNERNAME)
    if papier is not None and _REPO_ROOT.name == "_haupt" and _REPO_ROOT.parent == Path(papier):
        ort = _REPO_ROOT.parent.parent      # umbenannte Grundkopie `<Ort>/kalter-stern/_haupt`
        return ort, ort / TICKET_DACH
    return _REPO_ROOT.parent, _REPO_ROOT.parent / TICKET_DACH


def _neues_dach(dach: Path):
    """`<Ort>/ks-bau` zum alten Ticket-Dach `dach`, oder None (kein neuer Ort, `wurzeln.ticket_orte`)."""
    neu = wurzeln.ticket_orte(wurzeln.CODE_ORDNERNAME, "1", str(dach))[1]
    return None if neu is None else Path(neu).parent


def _git_pfade() -> tuple:
    """(Pfade, Fehlertext|None) von `git worktree list`. Bei git-Ausfall: ([], Ursache); den Fehlertext zeigt
    `ticket_ordner_meldungen()` laut im Bericht."""
    try:
        res = lastsicht.run(subprocess.Popen, ["git", "worktree", "list", "--porcelain"],
                            cwd=str(_REPO_ROOT), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], "git nicht ausfuehrbar (%s)" % type(exc).__name__
    if res is None or res.returncode != 0:
        return [], "git worktree list scheiterte (Exit %s)" % getattr(res, "returncode", "?")
    return [Path(z[len("worktree "):]) for z in res.stdout.splitlines() if z.startswith("worktree ")], None


def _ticket_nr(p: Path) -> bool:
    return p.name.isascii() and p.name.isdigit()


def worktrees(git: tuple | None = None) -> list:
    """[(Pfad, set_id|None)] aller Geschwister-Ordner des Repos (Hauptordner: set_id None) und aller Ticket-Ordner
    `<Elternordner>/Bau_System.worktrees/<nr>` (set_id `ticket-<nr>`). Nicht lesbare/nicht erkannte Ticket-Ordner
    liefert `ticket_ordner_meldungen()`. `git` ist das Ergebnis von `_git_pfade()` (je Lauf einmal holen und an beide
    Funktionen geben). Faellt git aus, bleibt nur der Start-Ordner (Rueckfall): ein Ticket-Ordner unter dem Dach als
    `ticket-<nr>`, sonst der Hauptordner mit None; die Ursache meldet `ticket_ordner_meldungen()` als laute Zeile."""
    elternordner, dach = _eltern_und_dach()
    daecher = [d for d in (dach, _neues_dach(dach)) if d is not None]
    ergebnis = []
    for p in (git if git is not None else _git_pfade())[0]:
        if p.parent in daecher:
            if _ticket_nr(p) and p.is_dir():
                ergebnis.append((p, "ticket-" + p.name))
            continue
        if p.name == "_haupt" and p.parent == elternordner / "kalter-stern" and p.is_dir():
            ergebnis.append((p, None))          # umbenannte Grundkopie des Hauptordners
            continue
        if p.parent != elternordner or not p.is_dir():
            continue
        m = re.match(r"^Bau_System_(set-[A-Za-z0-9-]+)$", p.name)
        if m:
            ergebnis.append((p, m.group(1)))
        elif p.name == "Bau_System":
            ergebnis.append((p, None))
    if not ergebnis:
        if _REPO_ROOT.parent in daecher and _ticket_nr(_REPO_ROOT):
            ergebnis = [(_REPO_ROOT, "ticket-" + _REPO_ROOT.name)]
        else:
            ergebnis = [(_REPO_ROOT, None)]
    return ergebnis


def ticket_ordner_meldungen(git: tuple | None = None) -> list:
    """Laut zu meldende Ticket-Ordner, die `worktrees()` nicht zaehlt: [(Pfad, Grund)]. `git` wie bei `worktrees()`.
    Gemeldet werden: von git gefuehrte Pfade unter dem Dach mit Nicht-Ziffern-Namen oder ohne Ordner, nicht lesbare
    Ordner, Ordner unter dem Dach, die git nicht als Worktree fuehrt. Existiert das Dach nicht: keine Meldung.
    Faellt git aus: genau eine Zeile mit der Ursache; gezaehlt wird dann nur der Start-Ordner."""
    dach = _eltern_und_dach()[1]
    git, git_fehler = git if git is not None else _git_pfade()
    if git_fehler:
        return [("git worktree list", "%s — Ticket-Ordner nicht ermittelbar (Ursache: git, nicht die Ordner); "
                 "gezaehlt wird nur der Start-Ordner %s" % (git_fehler, _REPO_ROOT))]
    neu = _neues_dach(dach)
    meldungen = []
    for d in (d for d in (dach, neu) if d is not None):
        # Am neuen Dach zaehlen nur Ziffern-Namen: dort liegt auch die Grundkopie `_haupt`.
        gilt = (lambda p: _ticket_nr(p)) if d == neu else (lambda p: True)
        for p in git:
            if p.parent != d or not gilt(p):
                continue
            if not _ticket_nr(p):
                meldungen.append((str(p), "von git gefuehrt, Name ist keine Ticketnummer (nur Ziffern erkannt) — nicht gezaehlt"))
            elif not p.is_dir():
                meldungen.append((str(p), "von git gefuehrt, aber Ordner fehlt — nicht gezaehlt"))
        if not d.is_dir():
            continue
        try:
            unter_dach = sorted(d.iterdir())
        except OSError as exc:
            meldungen.append((str(d), "Dach-Ordner nicht lesbar (%s) — Ticket-Ordner nicht gezaehlt" % type(exc).__name__))
            continue
        bekannt = set(git)
        for p in unter_dach:
            if p in bekannt or not gilt(p) or not p.is_dir():
                continue
            meldungen.append((str(p), "Ordner unter dem Ticket-Dach, von git nicht als Worktree gefuehrt — nicht gezaehlt"))
        for p in git:
            if p.parent == d and _ticket_nr(p) and p.is_dir():
                try:
                    next(p.iterdir(), None)
                except OSError as exc:
                    meldungen.append((str(p), "Ordner nicht lesbar (%s) — Zaehlung unvollstaendig" % type(exc).__name__))
    return meldungen


def ticket_ordner_zaehlung(wts: list, d: dict) -> list:
    """[(Kennung, Pfad, mitschriften, bau_zeilen, graph_starts|None)] je Ticket-Ordner aus `wts`.
    graph_starts None: Checkpoint-Quelle nicht messbar (steht dann im Graph-Abschnitt)."""
    gl = d.get("graph_lokal") or {}
    ergebnis = []
    for wt, set_id in wts:
        if not (set_id and set_id.startswith("ticket-") and wt.parent.name in (TICKET_DACH, wurzeln.CODE_ORDNERNAME)):
            continue
        praefix = str(wt)
        trenner = praefix + os.sep
        mit = sum(1 for m in d["mitschriften"] if m["datei"].startswith(trenner))
        bau = sum(1 for b in d["bau_berichte"] if b["datei"].startswith(trenner))
        graph = None if (not gl or "fehler" in gl) else sum(n for (s_, _w), n in gl["zaehler"].items() if s_ == set_id)
        ergebnis.append((set_id, praefix, mit, bau, graph))
    return sorted(ergebnis)


def _zaehle(u, schluessel: str, n: int = 1) -> None:
    if u is not None:
        u[schluessel] = u.get(schluessel, 0) + n


def mitschriften_lesen(wts: list, von: datetime, bis: datetime, uebersprungen: dict | None = None) -> list:
    """Pruef-Mitschriften mit Datei-Zeit im Fenster: [{"datei","welle","kennung","set_id","zeit","zeilen"}].
    Unlesbare Dateien werden in `uebersprungen["mitschriften_dateien"]` gezaehlt."""
    ergebnis = []
    for wt, set_id in wts:
        ordner = wurzeln.runtime_pfad(wt)
        if not ordner.is_dir():
            continue
        for datei in ordner.glob("*_gegencheck_*.log"):
            m = _MITSCHRIFT_NAME.match(datei.name)
            if not m:
                continue
            try:
                zeit = datetime.fromtimestamp(datei.stat().st_mtime, tz=timezone.utc)
                if not (von <= zeit <= bis):
                    continue
                text = datei.read_text(encoding="utf-8", errors="replace")
            except OSError:
                _zaehle(uebersprungen, "mitschriften_dateien")
                continue
            zeilen = []
            for z in text.splitlines():
                zm = _VERDIKT_ZEILE.match(z)
                if zm:
                    zeilen.append(zm.group("v") or zm.group("f"))
            ergebnis.append({"datei": str(datei), "welle": m.group("welle"), "kennung": m.group("kennung"),
                             "set_id": set_id, "zeit": zeit, "zeilen": zeilen})
    return ergebnis


def bau_berichte_lesen(wts: list, von: datetime, bis: datetime, uebersprungen: dict | None = None) -> list:
    """Bau-Berichte (JSONL) im Fenster; unlesbare Dateien/Zeilen -> `uebersprungen["bau_dateien"|"bau_zeilen"]`."""
    ergebnis = []
    for wt, wt_set in wts:
        ordner = wurzeln.runtime_pfad(wt, "bau_berichte")
        if not ordner.is_dir():
            continue
        for datei in ordner.glob("*.jsonl"):
            try:
                zeilen = datei.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                _zaehle(uebersprungen, "bau_dateien")
                continue
            for z in zeilen:
                try:
                    e = json.loads(z)
                    ts = parse_zeit(e["ts"])
                except (ValueError, KeyError, TypeError):
                    _zaehle(uebersprungen, "bau_zeilen")
                    continue
                if von <= ts <= bis:
                    ergebnis.append({"ts": ts, "welle": e.get("welle_id"), "set_id": e.get("set_id") or wt_set,
                                     "cli": e.get("cli"), "model": e.get("model"), "datei": str(datei)})
    return ergebnis


# --------------------------------------------------------------------------- #
# Langfuse
# --------------------------------------------------------------------------- #
def _langfuse_get(pfad: str, params: dict) -> dict:
    """Ein Lese-Aufruf an Langfuse. Tests ersetzen diese Funktion."""
    alt = spuren_backend.HTTP_TIMEOUT_S
    spuren_backend.HTTP_TIMEOUT_S = max(alt, HTTP_TIMEOUT_S)
    try:
        return spuren_backend._anfrage("GET", pfad, params)
    finally:
        spuren_backend.HTTP_TIMEOUT_S = alt


def beobachtungen(name: str, von: datetime, bis: datetime) -> tuple:
    """Alle Beobachtungen eines Namens mit Start in [von, bis]: (liste, abgeschnitten)."""
    liste: list = []
    cursor = None
    for _seite in range(LANGFUSE_MAX_SEITEN):
        params = {"name": name, "fields": "core,basic,time,metadata", "limit": LANGFUSE_SEITE,
                  "fromStartTime": _iso(von), "toStartTime": _iso(bis)}
        if cursor:
            params["cursor"] = cursor
        try:
            antwort = _langfuse_get("/api/public/v2/observations", params)
        except spuren_backend.SpurenBackendFehler as exc:
            raise QuelleFehler(str(exc)) from None
        daten = antwort.get("data") if isinstance(antwort, dict) else None
        if not isinstance(daten, list):
            raise QuelleFehler("Langfuse v2/observations: Antwort ohne data-Liste")
        liste.extend(daten)
        meta = antwort.get("meta")
        cursor = meta.get("cursor") if isinstance(meta, dict) else None
        if not cursor:
            return liste, False
    return liste, True


def _kennung_text(wert):
    """Langfuse liefert rein ziffernhaltige Kennungen (12 Hex-Zeichen nur aus 0-9) als JSON-Zahl zurueck;
    zurueck zum 12-stelligen Text (fuehrende Nullen). Beleg: Messung 2026-10-24, Kennung 208372316606."""
    if isinstance(wert, bool) or wert is None:
        return wert
    if isinstance(wert, float) and wert.is_integer():
        wert = int(wert)
    if isinstance(wert, int):
        return str(wert).zfill(12)
    return str(wert)


def als_huelle(b: dict) -> dict:
    md = b.get("metadata") if isinstance(b.get("metadata"), dict) else {}
    start = parse_zeit(b["startTime"]) if b.get("startTime") else None
    ende = parse_zeit(b["endTime"]) if b.get("endTime") else None
    return {"id": b.get("id"), "trace_id": b.get("traceId"), "start": start, "ende": ende,
            "welle": md.get("welle_id"), "set_id": md.get("set_id"), "anlass": md.get("anlass"),
            "pruefung_id": _kennung_text(md.get("pruefung_id")), "cli": md.get("cli"), "model": md.get("model"),
            "root": b.get("isRootObservation"), "start_time": b.get("startTime"), "feedback_stats": None}


def huellen_lesen(von: datetime, bis: datetime) -> tuple:
    roh, abgeschnitten = beobachtungen(spuren_backend.HUELLE_NAME,
                                       von - timedelta(seconds=HUELLEN_VORLAUF_S), bis)
    # Nachtraegliche Verbrauchs-Pakete belegen keine laufende Aufzeichnung.
    huellen = [h for b in roh if (h := als_huelle(b))["anlass"] != "sitzung"]
    if not huellen:
        raise QuelleFehler("Quelle leer: Langfuse lieferte fehlerfrei 0 Lauf-Huellen (%s; ohne Sitzungs-Nachtraege) im Fenster" % spuren_backend.HUELLE_NAME)
    return huellen, abgeschnitten


def urteile_haengen(huellen: list) -> str | None:
    """Score `pruef_urteil` an Pruef-Huellen haengen; None = ok, sonst Ursache."""
    ziel = [h for h in huellen if h["anlass"] == "pruefung" and h["start"]]
    try:
        spuren_backend._urteile_haengen(ziel)
    except spuren_backend.SpurenBackendFehler as exc:
        return str(exc)
    return None


# --------------------------------------------------------------------------- #
# Klassifikation Z-B
# --------------------------------------------------------------------------- #
def passt_set(a, b) -> bool:
    """None passt immer; sonst Gleichheit. Zusaetzlich passt eine Ticket-Kennung `ticket-<nr>` zu einer Huelle mit
    `unbekannt` (cli_adapter-Default ohne Set-Kennung), aber nie zu einer anderen ticket-/set-Kennung."""
    if a is None or b is None or a == b:
        return True
    return (a == "unbekannt" and str(b).startswith("ticket-")) or (b == "unbekannt" and str(a).startswith("ticket-"))


def graph_wurzeln_zuordnen(zaehler: dict, wurzeln: list) -> tuple:
    """(Wurzeln je (set_id, welle), mehrdeutig). Wurzeln ohne Set-Kennung (None/`unbekannt`), die zu keinem lokalen
    Schluessel gehoeren, fuellen den fehlenden Ticket-Schluessel derselben Welle auf — aber nur, wenn genau ein
    Ticket-Schluessel dieser Welle einen Fehlbestand hat. Bei mehreren wird nicht geraten: die Wurzeln bleiben unter
    `unbekannt`, die Lage steht in `mehrdeutig` als [{"welle","kennungen","wurzeln","fehlbestand"}]."""
    wz: Counter = Counter()
    pool: Counter = Counter()
    for w in wurzeln:
        k = (w["set_id"], w["welle"])
        if w["set_id"] in (None, "unbekannt") and k not in zaehler:
            pool[w["welle"]] += 1
        else:
            wz[k] += 1
    kandidaten: dict = defaultdict(list)
    for k in sorted((k for k in zaehler if str(k[0]).startswith("ticket-")), key=str):
        if zaehler[k] - wz.get(k, 0) > 0:
            kandidaten[k[1]].append(k)
    mehrdeutig = []
    for welle, ks in kandidaten.items():
        if not pool[welle]:
            continue
        if len(ks) == 1:
            nimm = min(zaehler[ks[0]] - wz.get(ks[0], 0), pool[welle])
            wz[ks[0]] += nimm
            pool[welle] -= nimm
        else:
            mehrdeutig.append({"welle": welle, "kennungen": [k[0] for k in ks], "wurzeln": pool[welle],
                               "fehlbestand": sum(zaehler[k] - wz.get(k, 0) for k in ks)})
    for welle, n in pool.items():
        if n:
            wz[("unbekannt", welle)] += n
    return wz, mehrdeutig


def ist_test_welle(welle) -> bool:
    return bool(welle) and (welle in TEST_WELLEN or str(welle).startswith(TEST_PRAEFIX))


def _ueberlappt(h: dict, a: datetime, b: datetime, fenster_ende: datetime | None) -> bool:
    """Huelle h ueberlappt [a, b]. Offene Huelle (ohne Ende): hoechstens HUELLEN_VORLAUF_S ab Start,
    nie ueber das Fenster-Ende hinaus."""
    if not h["start"] or h["start"] > b:
        return False
    ende = h["ende"]
    if ende is None:
        ende = h["start"] + timedelta(seconds=HUELLEN_VORLAUF_S)
        if fenster_ende is not None:
            ende = min(ende, fenster_ende)
    return ende >= a


def klassifiziere(mitschriften: list, huellen: list, zaehler: dict, fenster_ende: datetime | None = None) -> list:
    """Je Mitschrift ein Urteil: gefunden | a (Verlust vermutet; "belegt" bei Zaehlerfehlern) | b | unklar.

    S0-Regel: a nur mit Geschwister-Huelle der Welle im Zeitfenster UND zu wenigen Huellen der Kennung.
    b nur bei Zaehlern ohne Sendungs-Beleg im ganzen Fenster oder klarer Test-Mitschrift; sonst unklar."""
    nach_kennung: dict = defaultdict(list)
    nach_welle: dict = defaultdict(list)
    for h in huellen:
        if h["pruefung_id"]:
            nach_kennung[h["pruefung_id"]].append(h)
        nach_welle[h["welle"]].append(h)
    ergebnis = []
    for m in mitschriften:
        eigene = [h for h in nach_kennung.get(m["kennung"], []) if passt_set(m["set_id"], h["set_id"])]
        erwartet = max(1, len(m["zeilen"]))
        a = m["zeit"] - timedelta(seconds=MITSCHRIFT_VORLAUF_S)
        b = m["zeit"]
        # Geschwister koennen auch Bau-Huellen (anlass=bau) sein,
        # aber keine nachtraeglichen Sitzungs-Pakete.
        geschwister = [h for h in nach_welle.get(m["welle"], [])
                       if h["pruefung_id"] != m["kennung"] and passt_set(m["set_id"], h["set_id"])
                       and _ueberlappt(h, a, b, fenster_ende)]
        status, fehler_n = fehler_im_zeitraum(zaehler, a.timestamp(), b.timestamp())
        belegt = False
        if len(eigene) >= min(2, erwartet):
            klasse, grund = "gefunden", "%d Huelle(n) mit dieser Kennung" % len(eigene)
        elif geschwister:
            klasse = "a"
            belegt = fehler_n > 0
            arten = Counter(h["anlass"] or "ohne anlass" for h in geschwister)
            grund = "%d von %d Huelle(n) der Kennung angekommen, Geschwister-Huelle der Welle im Zeitraum (%s)" % (
                len(eigene), erwartet, ", ".join("%s %d" % kv for kv in sorted(arten.items())))
            if belegt:
                grund += "; BELEGT: Collector meldet %d verweigerte/fehlgeschlagene Spuren" % fehler_n
            elif status != "ok":
                grund += "; Zaehler fehlt (%s)" % ("teilweise" if status == "teilweise" else "ganz")
        elif status == "ok":
            klasse, grund = "b", "keine Huelle der Welle im Zeitraum, Zaehler decken das Fenster ab (keine Sendung belegt)"
            if fehler_n > 0:
                grund += "; Collector-Fehler im Fenster gehoeren zu anderen Sets (%d)" % fehler_n
        elif ist_test_welle(m["welle"]):
            klasse, grund = "b", "klar erkennbare Test-Mitschrift (%s)" % m["welle"]
        else:
            klasse = "unklar"
            grund = "Zaehler fehlt%s, keine Geschwister-Huelle" % (" (teilweise)" if status == "teilweise" else "")
        ergebnis.append(dict(m, klasse=klasse, grund=grund, belegt=belegt, n_huellen=len(eigene),
                             urteil_hinweis=None))
    return ergebnis


def urteil_abgleich(klassifiziert: list, huellen: list) -> list:
    """Hinweise, wo Mitschrift-Urteile und Scores `pruef_urteil` auseinandergehen (nur GO/NO-GO)."""
    scores: dict = defaultdict(Counter)
    for h in huellen:
        fs = (h.get("feedback_stats") or {}).get(spuren_backend.URTEIL_NAME)
        if fs and h["pruefung_id"]:
            for wert, n in (fs.get("values") or {}).items():
                scores[h["pruefung_id"]][wert] += n
    hinweise = []
    for m in klassifiziert:
        if m["klasse"] != "gefunden":
            continue
        soll = Counter(v for v in m["zeilen"] if v in ("GO", "NO-GO"))
        ist = Counter({k: v for k, v in scores.get(m["kennung"], {}).items() if k in ("GO", "NO-GO")})
        if soll != ist:
            hinweise.append({"kennung": m["kennung"], "welle": m["welle"], "mitschrift": dict(soll), "score": dict(ist)})
    return hinweise


# --------------------------------------------------------------------------- #
# Z-B-Bau
# --------------------------------------------------------------------------- #
def bau_zuordnen(berichte: list, huellen: list, toleranz_s: float = BAU_TOLERANZ_S) -> tuple:
    """(zugeordnet, ohne_huelle). Huelle gleich nach welle+set+cli+model, Ende nahe `ts`; jede Huelle nur einmal."""
    bau = [h for h in huellen if h["anlass"] == "bau" and (h["ende"] or h["start"])]
    frei = set(range(len(bau)))
    zugeordnet, ohne = 0, []
    for e in sorted(berichte, key=lambda x: x["ts"]):
        beste, abstand = None, None
        for i in frei:
            h = bau[i]
            if h["welle"] != e["welle"] or not passt_set(e["set_id"], h["set_id"]):
                continue
            if not passt_set(e.get("cli"), h.get("cli")) or not passt_set(e.get("model"), h.get("model")):
                continue
            d = abs(((h["ende"] or h["start"]) - e["ts"]).total_seconds())
            if d <= toleranz_s and (abstand is None or d < abstand):
                beste, abstand = i, d
        if beste is None:
            ohne.append(e)
        else:
            frei.discard(beste)
            zugeordnet += 1
    return zugeordnet, ohne


def bau_abstaende(berichte: list, huellen: list) -> list:
    """Messung der Toleranz: Abstand je Bericht zur naechsten Bau-Huelle (gleiche welle+set), Sekunden."""
    bau = [h for h in huellen if h["anlass"] == "bau" and (h["ende"] or h["start"])]
    ergebnis = []
    for e in berichte:
        ds = [abs(((h["ende"] or h["start"]) - e["ts"]).total_seconds()) for h in bau
              if h["welle"] == e["welle"] and passt_set(e["set_id"], h["set_id"])]
        if ds:
            ergebnis.append(min(ds))
    return sorted(ergebnis)


# --------------------------------------------------------------------------- #
# E4: Graph-Zaehlung
# --------------------------------------------------------------------------- #
def _uuid6_zeit(cid: str) -> datetime | None:
    h = str(cid).replace("-", "")
    try:
        t = (int(h[0:8], 16) << 28) | (int(h[8:12], 16) << 12) | int(h[13:16], 16)
    except ValueError:
        return None
    return datetime(1582, 10, 15, tzinfo=timezone.utc) + timedelta(microseconds=t // 10)


def graph_laeufe_lokal(wts: list, von: datetime, bis: datetime, uebersprungen: dict | None = None) -> dict:
    """{(set_id, welle): Anzahl Lauf-Starts} aus Checkpoints (source=input, step=-1); Fehler -> {"fehler": ...}.
    "zeiten": {(set_id, welle): [Start-Zeiten]}; unlesbare Zeilen -> `uebersprungen["checkpoint_zeilen"]`."""
    zaehl: Counter = Counter()
    zeiten: dict = defaultdict(list)
    gelesen = 0
    for wt, set_id in wts:
        db = wurzeln.runtime_pfad(wt, "graph_checkpoints.sqlite")
        if not db.is_file():
            continue
        try:
            con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True, timeout=5)
            try:
                zeilen = con.execute("select thread_id, checkpoint_id, metadata from checkpoints").fetchall()
            finally:
                con.close()
        except sqlite3.Error as exc:
            return {"fehler": "Checkpoint-Datei %s nicht lesbar (%s)" % (db, type(exc).__name__)}
        gelesen += 1
        for tid, cid, md in zeilen:
            try:
                meta = json.loads(md)
            except (TypeError, ValueError):
                _zaehle(uebersprungen, "checkpoint_zeilen")
                continue
            if meta.get("source") != "input" or meta.get("step") != -1:
                continue
            t = _uuid6_zeit(cid)
            if t and von <= t <= bis:
                zaehl[(set_id, tid)] += 1
                zeiten[(set_id, tid)].append(t)
    if not gelesen:
        return {"fehler": "keine Checkpoint-Datei graph_checkpoints.sqlite in den Worktrees gefunden"}
    return {"zaehler": zaehl, "dateien": gelesen, "zeiten": dict(zeiten)}


def ist_graph_test(welle) -> bool:
    return ist_test_welle(welle) or welle in GRAPH_TEST_WELLEN


def erklaere_checkpoint_ohne_wurzel(welle, zeiten: list, erste_wurzel: datetime | None) -> str:
    """Erklaerung fuer einen Checkpoint-Lauf ohne Wurzel in Langfuse; Unbekanntes laut als "unerklaert"."""
    if ist_graph_test(welle):
        return "Test-Welle (kein Echt-Lauf)"
    if erste_wurzel is not None and zeiten and max(zeiten) < erste_wurzel:
        return "Lauf vor der ersten Wurzel in Langfuse (%s) — vor Telemetrie" % _iso(erste_wurzel)
    return "UNERKLAERT"


def erklaere_wurzel_ohne_ende(w: dict) -> str:
    if ist_graph_test(w["welle"]):
        return "Test-Welle (kein Echt-Lauf)"
    return "UNERKLAERT (kein lauf_ende: abgebrochen, gestorben oder noch laufend)"


def graph_gegenseite(von: datetime, bis: datetime) -> dict:
    """Wurzeln `LangGraph` und `lauf_ende` aus Langfuse: {"wurzeln": [...], "ohne_ende": [...]} oder {"fehler"}."""
    try:
        wurzeln_roh, abg1 = beobachtungen("LangGraph", von, bis)
        enden_roh, abg2 = beobachtungen("lauf_ende", von, bis + timedelta(hours=1))
    except QuelleFehler as exc:
        return {"fehler": str(exc)}
    if not wurzeln_roh:
        return {"leer": "Quelle leer: Langfuse lieferte fehlerfrei 0 Wurzeln (LangGraph) im Fenster"}
    wurzeln = [als_huelle(b) for b in wurzeln_roh if b.get("isRootObservation", True)]
    mit_ende = {b.get("traceId") for b in enden_roh}
    ohne_ende = [w for w in wurzeln if w["trace_id"] not in mit_ende]
    return {"wurzeln": wurzeln, "ohne_ende": ohne_ende, "abgeschnitten": abg1 or abg2}


# --------------------------------------------------------------------------- #
# Beispiel-1-Werte
# --------------------------------------------------------------------------- #
def _clickhouse(sql: str) -> str:
    """Eine lesende Abfrage im ClickHouse-Container; Zugangsdaten nur aus den Container-Variablen."""
    befehl = ["docker", "exec", "-i", CLICKHOUSE_CONTAINER, "sh", "-c",
              'clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --format TSV']
    try:
        res = lastsicht.run(subprocess.Popen, befehl, input=sql, capture_output=True, text=True,
                            timeout=DOCKER_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as exc:
        raise QuelleFehler("docker nicht ausfuehrbar (%s)" % type(exc).__name__) from None
    if res.returncode != 0:
        zeile = (res.stderr or "").strip().splitlines()[:1]
        raise QuelleFehler("ClickHouse-Abfrage fehlgeschlagen (Exit %d: %s)"
                           % (res.returncode, zeile[0][:160] if zeile else "ohne Meldung"))
    return res.stdout.strip()


def _spitze(sql: str) -> int | str:
    """Abfrage "SELECT count(), max(wert)": Spitze oder "nicht messbar: Ursache" (nie 0 bei leerer Tabelle)."""
    try:
        zeile = _clickhouse(sql).splitlines()[0].split("\t")
        anzahl, wert = int(float(zeile[0])), int(float(zeile[1]))
    except QuelleFehler as exc:
        return "%s: %s" % (NICHT_MESSBAR, exc)
    except (ValueError, IndexError):
        return "%s: unlesbare Antwort" % NICHT_MESSBAR
    if anzahl == 0:
        return "%s: keine Messpunkte im Fenster (Quelle leer)" % NICHT_MESSBAR
    return wert


def clickhouse_werte(von: datetime, bis: datetime) -> dict:
    """RAM-Spitze im Fenster (system.asynchronous_metric_log MemoryResident, system.metric_log MemoryTracking),
    Platz aktiver Teile und Zeilenzahl (Momentwerte)."""
    zeit = "event_time >= toDateTime(%d) AND event_time <= toDateTime(%d)" % (von.timestamp(), bis.timestamp())
    ergebnis = {
        "ram_spitze": _spitze("SELECT count(), max(value) FROM system.asynchronous_metric_log "  # noqa: S608 - Zeitfilter ausschliesslich aus numerischen datetime-Zeitstempeln
                              "WHERE metric = 'MemoryResident' AND " + zeit),
        "ram_tracking_spitze": _spitze("SELECT count(), max(CurrentMetric_MemoryTracking) FROM system.metric_log WHERE " + zeit),  # noqa: S608 - Zeitfilter ausschliesslich aus numerischen datetime-Zeitstempeln
    }
    abfragen = {
        "platte_bytes": "SELECT sum(bytes_on_disk) FROM system.parts WHERE active",
        "zeilen_events": "SELECT count() FROM events_core FINAL WHERE is_deleted = 0",
    }
    for name, sql in abfragen.items():
        try:
            ergebnis[name] = int(float(_clickhouse(sql).splitlines()[0]))
        except QuelleFehler as exc:
            ergebnis[name] = "%s: %s" % (NICHT_MESSBAR, exc)
        except (ValueError, IndexError):
            ergebnis[name] = "%s: unlesbare Antwort" % NICHT_MESSBAR
    return ergebnis


_EINHEITEN = {"B": 1, "KB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3, "TB": 1000 ** 4}


def groesse_bytes(text: str) -> int:
    """"1.542GB" / "20.85kB" / "0B" (docker, dezimale Einheiten) -> Byte (auf die gezeigte Stelle gerundet)."""
    m = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)\s*", str(text))
    if not m or m.group(2).upper() not in _EINHEITEN:
        raise ValueError(text)
    return int(round(float(m.group(1)) * _EINHEITEN[m.group(2).upper()]))


def _docker_df() -> str:
    """`docker system df -v --format json` (nur lesend)."""
    try:
        res = lastsicht.run(subprocess.Popen, ["docker", "system", "df", "-v", "--format", "json"],
                            capture_output=True, text=True, timeout=DOCKER_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as exc:
        raise QuelleFehler("docker nicht ausfuehrbar (%s)" % type(exc).__name__) from None
    if res.returncode != 0:
        zeile = (res.stderr or "").strip().splitlines()[:1]
        raise QuelleFehler("docker system df fehlgeschlagen (Exit %d: %s)" % (
            res.returncode, zeile[0][:160] if zeile else "ohne Meldung"))
    return res.stdout


def volumen_werte() -> dict:
    """{Volume-Name: Byte} der Volumes ks-langfuse_* (ClickHouse UND MinIO u. a.) oder {"fehler": Ursache}."""
    try:
        daten = json.loads(_docker_df())
        volumen = daten["Volumes"]
        werte = {v["Name"]: groesse_bytes(v["Size"]) for v in volumen if str(v.get("Name", "")).startswith(VOLUME_PRAEFIX)}
    except QuelleFehler as exc:
        return {"fehler": str(exc)}
    except (ValueError, KeyError, TypeError):
        return {"fehler": "docker system df: unlesbare Antwort"}
    if not werte:
        return {"fehler": "docker system df: keine Volumes mit Praefix %s (Quelle leer)" % VOLUME_PRAEFIX}
    return {"werte": werte}


def platten_zuwachs(werte: dict, volumen: dict, stand_datei: Path | None, jetzt: datetime) -> list:
    """Zeilen (Wert, Stand, Zuwachs, Quelle): ClickHouse system.parts und jedes Volume ks-langfuse_* (docker system df -v),
    jeweils gegen den Start-Stand (`--start-stand`); Summe der Volumes. Fehlende Quelle -> "nicht messbar"."""
    q_parts, q_vol = "ClickHouse system.parts (aktive Teile)", "docker system df -v"
    aktuell: dict = {}
    zeilen_fehler = []
    if isinstance(werte.get("platte_bytes"), int):
        aktuell["ClickHouse system.parts"] = (werte["platte_bytes"], q_parts)
    else:
        zeilen_fehler.append(("ClickHouse system.parts", werte.get("platte_bytes"), q_parts))
    if "fehler" in volumen:
        zeilen_fehler.append(("Volumes %s*" % VOLUME_PRAEFIX, "%s: %s" % (NICHT_MESSBAR, volumen["fehler"]), q_vol))
    else:
        for name, b in sorted(volumen["werte"].items()):
            aktuell[name] = (b, q_vol)
        aktuell["Summe Volumes %s*" % VOLUME_PRAEFIX] = (sum(volumen["werte"].values()), q_vol)
    alt, hinweis = None, None
    if stand_datei is None:
        hinweis = "%s: --start-stand nicht angegeben" % NICHT_MESSBAR
    elif stand_datei.is_file():
        try:
            alt = json.loads(stand_datei.read_text(encoding="utf-8"))
            dt = (jetzt - parse_zeit(alt["zeit"])).total_seconds()
            alt["_dt"] = dt
        except (OSError, ValueError, KeyError):
            alt, hinweis = None, "%s: Start-Stand-Datei unlesbar" % NICHT_MESSBAR
    elif aktuell:
        stand_datei.parent.mkdir(parents=True, exist_ok=True)
        stand_datei.write_text(json.dumps({"zeit": _iso(jetzt), "werte": {k: v[0] for k, v in aktuell.items()}}),
                               encoding="utf-8")
        hinweis = "Start-Stand jetzt angelegt (%s) — Zuwachs erst beim naechsten Lauf" % stand_datei
    zeilen = []
    for name, (b, quelle) in aktuell.items():
        if alt is not None and name in alt.get("werte", {}):
            z = "%s Byte in %.1f h (Start-Stand %s)" % (format(b - int(alt["werte"][name]), "+,"), alt["_dt"] / 3600, alt["zeit"])
        elif alt is not None:
            z = "%s: Wert fehlt im Start-Stand" % NICHT_MESSBAR
        else:
            z = hinweis
        zeilen.append((name, format(b, ","), z, quelle))
    for name, wert, quelle in zeilen_fehler:
        zeilen.append((name, wert, hinweis or "%s: Stand fehlt" % NICHT_MESSBAR, quelle))
    return zeilen


def ram_obergrenze(von: datetime, bis: datetime) -> str:
    try:
        serien = prom_bereich(RAM_ABFRAGE, von, bis)
    except QuelleFehler as exc:
        return "%s: %s" % (NICHT_MESSBAR, exc)
    werte = [v for _l, pts in serien for _t, v in pts]
    if not werte:
        return "%s: keine Messpunkte fuer vmmemWSL im Fenster" % NICHT_MESSBAR
    return "%.2f GiB (Maximum aus %d Messpunkten)" % (max(werte) / 2 ** 30, len(werte))


def sets_je_stunde(huellen: list, von: datetime, bis: datetime) -> dict:
    """Aktive Sets je Startstunde (UTC); Lauf-Huellen aus huellen_lesen()."""
    je: dict = defaultdict(set)
    for h in huellen:
        if h["start"] and von <= h["start"] <= bis and h["set_id"]:
            je[h["start"].strftime("%Y-%m-%dT%H:00Z")].add(h["set_id"])
    return {k: len(v) for k, v in sorted(je.items())}


# --------------------------------------------------------------------------- #
# K108
# --------------------------------------------------------------------------- #
def k108_pruefen(konfig: Path = COLLECTOR_KONFIG) -> str:
    try:
        import yaml
        daten = yaml.safe_load(konfig.read_text(encoding="utf-8"))
    except ImportError:
        return "nicht pruefbar: PyYAML fehlt"
    except (OSError, ValueError) as exc:
        return "nicht pruefbar: Konfiguration nicht lesbar (%s)" % type(exc).__name__
    pipelines = ((daten or {}).get("service") or {}).get("pipelines") or {}
    gefunden, geprueft, ausnahme = [], 0, False
    for pname, p in pipelines.items():
        if EXPORTER not in (p.get("exporters") or []):
            continue
        geprueft += 1
        prozessoren = p.get("processors") or []
        for proz in prozessoren:
            if proz == AUSNAHME_NAME and (daten.get("processors") or {}).get(proz) == ERLAUBTE_AUSNAHME:
                if prozessoren[0] == proz and prozessoren.count(proz) == 1:
                    ausnahme = True
                    continue
                eintrag = "%s: %s (Ausnahme gilt nur als erster Prozessor und genau einmal)" % (pname, proz)
                if eintrag not in gefunden:
                    gefunden.append(eintrag)
            elif str(proz).split("/")[0] in VERBOTENE_PROZESSOREN:
                gefunden.append("%s: %s" % (pname, proz))
    if not geprueft:
        return "nicht pruefbar: keine Pipeline mit Exporter %s gefunden" % EXPORTER
    if gefunden:
        return "VERLETZT: " + ", ".join(gefunden)
    ok = "ok: %d Pipeline(n) mit %s ohne %s" % (geprueft, EXPORTER, "/".join(VERBOTENE_PROZESSOREN))
    if ausnahme:
        ok += "; einzige Ausnahme %s (exakt die gepruefte Konfiguration)" % AUSNAHME_NAME
    return ok


# --------------------------------------------------------------------------- #
# Bericht
# --------------------------------------------------------------------------- #
def _tabelle(kopf: list, zeilen: list) -> list:
    if not zeilen:
        return ["_keine Eintraege_", ""]
    out = ["| " + " | ".join(kopf) + " |", "|" + "|".join("---" for _ in kopf) + "|"]
    out += ["| " + " | ".join(str(c) for c in z) + " |" for z in zeilen]
    return out + [""]


def sammle(von: datetime, bis: datetime, stand_datei: Path | None = None, jetzt: datetime | None = None) -> dict:
    jetzt = jetzt or datetime.now(timezone.utc)
    git = _git_pfade()
    wts = worktrees(git)
    daten: dict = {"von": von, "bis": bis, "worktrees": [str(p) for p, _s in wts], "git_fehler": git[1]}
    daten["zaehler"] = zaehler_lesen(von, bis)
    daten["uebersprungen"] = {}
    daten["mitschriften"] = mitschriften_lesen(wts, von, bis, daten["uebersprungen"])
    daten["bau_berichte"] = bau_berichte_lesen(wts, von, bis, daten["uebersprungen"])
    daten["mitschriften_fehler"] = None if daten["mitschriften"] else (
        "keine Pruef-Mitschriften im Fenster gefunden (Ordner _runtime fehlt oder leer in %d Worktree(s))" % len(wts))
    daten["bau_fehler"] = None if daten["bau_berichte"] else (
        "keine Bau-Berichte im Fenster gefunden (Ordner _runtime/bau_berichte fehlt oder leer in %d Worktree(s))" % len(wts))
    daten["huellen_fehler"] = None
    huellen: list = []
    try:
        huellen, daten["huellen_abgeschnitten"] = huellen_lesen(von, bis)
    except QuelleFehler as exc:
        daten["huellen_fehler"] = str(exc)
        daten["huellen_abgeschnitten"] = False
    daten["huellen"] = huellen
    daten["urteil_fehler"] = urteile_haengen(huellen) if huellen else None
    if daten["huellen_fehler"]:
        daten["klassifiziert"] = []
    else:
        daten["klassifiziert"] = klassifiziere(daten["mitschriften"], huellen, daten["zaehler"], bis)
    daten["urteil_hinweise"] = urteil_abgleich(daten["klassifiziert"], huellen) if not daten["urteil_fehler"] else []
    if daten["huellen_fehler"] or daten["bau_fehler"]:
        daten["bau"] = None
    else:
        zug, ohne = bau_zuordnen(daten["bau_berichte"], huellen)
        daten["bau"] = {"zugeordnet": zug, "ohne_huelle": ohne}
    daten["graph_lokal"] = graph_laeufe_lokal(wts, von, bis, daten["uebersprungen"])
    daten["graph_langfuse"] = graph_gegenseite(von, bis)
    daten["ticket_ordner"] = ticket_ordner_zaehlung(wts, daten)
    daten["ticket_ordner_meldungen"] = ticket_ordner_meldungen(git)
    gl, gg = daten["graph_lokal"], daten["graph_langfuse"]
    if "leer" in gg:
        if "fehler" not in gl and sum(gl["zaehler"].values()) > 0:
            gg = daten["graph_langfuse"] = {"fehler": gg["leer"] + " — lokal gibt es aber %d Lauf-Starts" % sum(gl["zaehler"].values())}
        else:
            gg = daten["graph_langfuse"] = dict(wurzeln=[], ohne_ende=[], abgeschnitten=False, ruhig=True)
    daten["graph_fehlt"] = None
    daten["graph_mehrdeutig"] = []
    daten["graph_unerklaert"] = None
    daten["graph_erklaerungen"] = {"fehlt": [], "ohne_ende": []}
    if "fehler" not in gl and "fehler" not in gg:
        wz, mehrdeutig = graph_wurzeln_zuordnen(gl["zaehler"], gg["wurzeln"])
        daten["graph_mehrdeutig"] = mehrdeutig
        md_wellen = {m["welle"]: m for m in mehrdeutig}
        erste = min((w["start"] for w in gg["wurzeln"] if w["start"]), default=None)
        fehlt = sorted(((s_, w_) for (s_, w_), n in gl["zaehler"].items()
                        if n > wz.get((s_, w_), 0) and not (w_ in md_wellen and s_ in md_wellen[w_]["kennungen"])),
                       key=lambda x: (str(x[0]), str(x[1])))
        for s_, w_ in fehlt:
            daten["graph_erklaerungen"]["fehlt"].append(
                (s_, w_, gl["zaehler"][(s_, w_)], wz.get((s_, w_), 0),
                 erklaere_checkpoint_ohne_wurzel(w_, gl["zeiten"].get((s_, w_), []), erste)))
        for w in gg["ohne_ende"]:
            daten["graph_erklaerungen"]["ohne_ende"].append((w, erklaere_wurzel_ohne_ende(w)))
        # mehrdeutige Wellen: nur der Teil des Fehlbestands, den auch alle kennungslosen Wurzeln nicht decken koennten
        daten["graph_fehlt"] = (sum(max(0, n - wz.get(k, 0)) for k, n in gl["zaehler"].items()
                                    if not (k[1] in md_wellen and k[0] in md_wellen[k[1]]["kennungen"]))
                                + sum(max(0, m["fehlbestand"] - m["wurzeln"]) for m in mehrdeutig))
        daten["graph_unerklaert"] = (sum(1 for e in daten["graph_erklaerungen"]["fehlt"] if e[4].startswith("UNERKLAERT"))
                                     + sum(1 for _w, e in daten["graph_erklaerungen"]["ohne_ende"] if e.startswith("UNERKLAERT")))
    daten["ram"] = ram_obergrenze(von, bis)
    daten["clickhouse"] = clickhouse_werte(von, bis)
    daten["volumen"] = volumen_werte()
    daten["platten_zuwachs"] = platten_zuwachs(daten["clickhouse"], daten["volumen"], stand_datei, jetzt)
    daten["sets_stunde"] = sets_je_stunde(huellen, von, bis)
    daten["k108"] = k108_pruefen()
    return daten


def _graph_nm(d: dict):
    """Ursache, wenn die Graph-Zaehlung nicht messbar ist, sonst None."""
    gl, gg = d["graph_lokal"], d["graph_langfuse"]
    if "fehler" in gl:
        return gl["fehler"]
    if "fehler" in gg:
        return gg["fehler"]
    return None


def _zusammenfassung(d: dict) -> list:
    k = Counter(m["klasse"] for m in d["klassifiziert"])
    belegt = sum(1 for m in d["klassifiziert"] if m["klasse"] == "a" and m.get("belegt"))
    z = d["zaehler"]
    if d["huellen_fehler"]:
        s1 = "Der Abgleich der Prüf-Mitschriften mit Langfuse ist nicht messbar (%s)." % d["huellen_fehler"]
    elif d["mitschriften_fehler"]:
        s1 = "Die Prüf-Mitschriften sind nicht messbar (%s)." % d["mitschriften_fehler"]
    else:
        s1 = ("Von %d Prüf-Mitschriften sind %d in Langfuse angekommen; bei %d wird ein Verlust vermutet (a, davon %d durch "
              "Zähler belegt), %d wurden nicht gesendet (b) und %d sind unklar." % (
                  len(d["klassifiziert"]), k["gefunden"], k["a"], belegt, k["b"], k["unklar"]))
    if "fehler" in z:
        s2 = "Die Zähler des Sammel-Dienstes sind nicht messbar: %s." % z["fehler"]
    else:
        s2 = ("Der Sammel-Dienst nahm %d Spuren an und gab %d an Langfuse weiter (verweigert %d, Sendefehler %d, "
              "absichtlich verworfen %s (%s))." % (
                  z["summen"]["accepted"], z["summen"]["sent"], z["summen"]["refused"],
                  z["summen"]["send_failed"] + z["summen"]["enqueue_failed"],
                  z["verworfen"], AUSNAHME_NAME))
    teile = []
    if d["bau"] is None:
        teile.append("Bau-Berichte nicht messbar (%s)" % (d["huellen_fehler"] or d["bau_fehler"]))
    else:
        teile.append("%d von %d Bau-Berichten haben ihre Hülle" % (d["bau"]["zugeordnet"], len(d["bau_berichte"])))
    nm = _graph_nm(d)
    if nm:
        teile.append("Graph-Läufe nicht messbar (%s)" % nm)
    else:
        teile.append("%d Graph-Läufe ohne Wurzel in Langfuse (%d davon unerklärt)" % (d["graph_fehlt"], d["graph_unerklaert"]))
        if d.get("graph_mehrdeutig"):
            teile.append("%d Welle(n) mit mehrdeutiger Graph-Zuordnung (Abschnitt Graph)" % len(d["graph_mehrdeutig"]))
    if d.get("git_fehler"):
        teile.append("git-Ausfall (%s): nur der Start-Ordner wurde gelesen, Ticket-Ordner nicht ermittelt" % d["git_fehler"])
    teile.append("Regel gegen Spuren-Verlust durch Auswahl (K108): %s" % d["k108"])
    teile.append("alle Aussagen gelten nur auf den ausgewiesenen Strecken (Abschnitt Abdeckung); die Strecke "
                 "Hülle → Sammel-Dienst ist nicht einzeln gezählt")
    return [s1, s2, "; ".join(teile) + "."]


def _abdeckung(d: dict) -> list:
    z = d["zaehler"]
    gl = d["graph_lokal"]
    def n_oder_nm(n, fehler):
        return "nicht messbar (%s)" % fehler if fehler else str(n)
    zeilen = [
        ("Prüf-Läufe (Gegencheck, Plan-Gegencheck, Audit)", "Ende-zu-Ende: Mitschrift-Datei → Hülle mit `pruefung_id` in Langfuse (Z-B)",
         n_oder_nm(len(d["mitschriften"]), d["huellen_fehler"] or d["mitschriften_fehler"])),
        ("Bau-Läufe über `scripts/build.py`", "Bau-Bericht-Zeile → Hülle `anlass=bau` (Z-B-Bau)",
         n_oder_nm(len(d["bau_berichte"]), d["huellen_fehler"] or d["bau_fehler"])),
        ("Graph-Läufe", "Checkpoint-Lauf-Start → Wurzel `LangGraph` in Langfuse (E4)",
         n_oder_nm(sum(gl["zaehler"].values()) if "fehler" not in gl else 0, _graph_nm(d))),
        ("Panel-, Smoke-, direkte Hüllen-Läufe ohne `pruefung_id` ohne Bau-Bericht; Kind-Spuren der Modell-Programme",
         "nur ab Sammel-Dienst: Zähler angenommen → weitergegeben (Z-A); keine Einzel-Gegenzählung",
         "Z-A: " + ("nicht messbar (%s)" % z["fehler"] if "fehler" in z else "%d Spuren gesamt" % z["summen"]["sent"])),
    ]
    out = ["## Abdeckung — welche Strecke ist gezählt", ""]
    out += _tabelle(["Lauf-Klasse", "Gezählte Strecke", "Gezählt (Fenster)"], zeilen)
    out += ["**Blindstelle:** die Strecke **Hülle → Sammel-Dienst** (lokale Schleife auf 127.0.0.1) ist für Läufe ohne eigene "
            "Einzel-Gegenzählung nicht erfasst; Panel-, Smoke- und direkte Hüllen-Läufe sowie Kind-Spuren sind nur ab dem "
            "Sammel-Dienst (Z-A) belegt. „Null verlorene Spuren“ heißt deshalb: null auf den ausgewiesenen Strecken.", ""]
    u = d["uebersprungen"]
    if any(u.values()):
        out += ["Übersprungen (nicht lesbar): " + ", ".join("%s %d" % (k.replace("_", " "), v) for k, v in sorted(u.items()) if v) + ".", ""]
    else:
        out += ["Übersprungen (nicht lesbar): keine Datei, keine Zeile.", ""]
    return out


def _zeit_text(t: float) -> str:
    return _iso(datetime.fromtimestamp(t, tz=timezone.utc))


def _ticket_ordner_abschnitt(d: dict) -> list:
    out = ["## Ticket-Ordner (`%s/<nr>`, set_id `ticket-<nr>`)" % TICKET_DACH, ""]
    ticket = d.get("ticket_ordner") or []
    if ticket:
        zeilen = [(k, m, b, "nicht messbar" if g is None else g, pfad) for k, pfad, m, b, g in ticket]
        out += _tabelle(["Kennung", "Mitschriften im Fenster", "Bau-Zeilen im Fenster", "Graph-Lauf-Starts im Fenster", "Ordner"], zeilen)
    else:
        out += ["Keine Ticket-Ordner unter `%s` gefunden — es wurde kein Ticket-Ordner gezählt." % TICKET_DACH, ""]
    melde = d.get("ticket_ordner_meldungen") or []
    if melde:
        out += ["**Nicht gezählt (laut gemeldet):**", ""] + ["- `%s` — %s" % (p, g) for p, g in melde] + [""]
    return out


def bericht_text(d: dict) -> str:
    z = d["zaehler"]
    out = ["# Langfuse-Verlust-Bericht", "",
           "Fenster: %s bis %s (UTC) · erzeugt %s" % (_iso(d["von"]), _iso(d["bis"]), _iso(datetime.now(timezone.utc))), "",
           "## Zusammenfassung (einfach)", ""]
    out += _zusammenfassung(d) + [""]
    out += ["## " + BEKANNTE_GRENZEN_TITEL, ""] + ["%d. %s" % (i, t) for i, t in enumerate(BEKANNTE_GRENZEN, 1)] + [""]
    out += _abdeckung(d)

    out += _ticket_ordner_abschnitt(d)

    out += ["## Z-A — Zähler des Sammel-Dienstes (Exporter `%s`)" % EXPORTER, ""]
    if "fehler" in z:
        out += ["%s: %s" % (NICHT_MESSBAR, z["fehler"]), ""]
    else:
        luecken = [(a, b) for a, b in z["luecken"] if b > d["von"].timestamp()]
        verworfen = z["verworfen"]
        if verworfen.startswith(NICHT_MESSBAR):
            verworfen = "absichtlich verworfen " + verworfen
        out += _tabelle(["Zähler", "Summe im Fenster"],
                        [(n, int(v)) for n, v in z["summen"].items()] + [("verworfen_auto_freigabe", verworfen)])
        out += ["Neustarts des Dienstes (Zähler-Resets) im Fenster: %d · Lücken ohne Zähler: %d%s" % (
            len(z["resets"]), len(luecken), " (Zeiträume dort: Zähler fehlt)" if luecken else ""), ""]
        ereignisse = ([("Zähler-Reset (Fenster-Grenze)", _zeit_text(a), _zeit_text(b)) for a, b in z["resets"]]
                      + [("Lücke (Zähler fehlt)", _zeit_text(a), _zeit_text(b)) for a, b in luecken])
        if ereignisse:
            out += _tabelle(["Ereignis", "von (UTC)", "bis (UTC)"], sorted(ereignisse, key=lambda e: e[1]))

    out += ["## Z-B — Prüf-Mitschriften gegen Langfuse", ""]
    if d["huellen_fehler"]:
        out += ["%s: %s" % (NICHT_MESSBAR, d["huellen_fehler"]), ""]
    elif d["mitschriften_fehler"]:
        out += ["%s: %s" % (NICHT_MESSBAR, d["mitschriften_fehler"]), ""]
    else:
        if d["huellen_abgeschnitten"]:
            out += ["**Achtung:** Hüllen-Abfrage abgeschnitten (Seitengrenze %d) — Zahlen unvollständig." % LANGFUSE_MAX_SEITEN, ""]
        out += ["Hinweis: „Geschwister“ sind andere Hüllen der Welle im Zeitfenster, auch Bau-Hüllen (`anlass=bau`), aber keine Sitzungs-Nachträge (`anlass=sitzung`); "
                "die Art steht je Zeile im Grund.", ""]
        k = Counter(m["klasse"] for m in d["klassifiziert"])
        out += _tabelle(["Klasse", "Anzahl", "Bedeutung"], [
            ("gefunden", k["gefunden"], "Hüllen in Langfuse vorhanden"),
            ("a", k["a"], "Verlust vermutet (Geschwister-Hülle da, Kennung unvollständig); belegt: %d" % sum(
                1 for m in d["klassifiziert"] if m["klasse"] == "a" and m.get("belegt"))),
            ("b", k["b"], "nicht gesendet (Zähler ohne Sendungs-Beleg oder klare Test-Mitschrift)"),
            ("unklar", k["unklar"], "Zähler fehlt im Zeitraum, nicht entscheidbar")])
        for klasse in ("a", "unklar"):
            zeilen = [(m["welle"], m["kennung"], m["set_id"] or "?", _iso(m["zeit"]), m["grund"])
                      for m in d["klassifiziert"] if m["klasse"] == klasse]
            if zeilen:
                out += ["### Klasse %s" % klasse, ""] + _tabelle(["Welle", "Kennung", "Set", "Datei-Zeit", "Grund"], zeilen)
        b_nach_welle = Counter(m["welle"] for m in d["klassifiziert"] if m["klasse"] == "b")
        if b_nach_welle:
            out += ["### Klasse b nach Welle", ""] + _tabelle(["Welle", "Anzahl"], sorted(b_nach_welle.items()))
        if d["urteil_fehler"]:
            out += ["Urteil-Abgleich (Score `pruef_urteil`): %s: %s" % (NICHT_MESSBAR, d["urteil_fehler"]), ""]
        elif not any(m["klasse"] == "gefunden" for m in d["klassifiziert"]):
            out += ["Urteil-Abgleich: %s: keine gefundenen Läufe zum Vergleichen (Quelle leer)." % NICHT_MESSBAR, ""]
        elif d["urteil_hinweise"]:
            out += ["### Hinweis: Urteile weichen ab", ""] + _tabelle(
                ["Welle", "Kennung", "Mitschrift", "Score"],
                [(h["welle"], h["kennung"], h["mitschrift"], h["score"]) for h in d["urteil_hinweise"]])
        else:
            out += ["Urteil-Abgleich (Mitschrift gegen Score `pruef_urteil`): keine Abweichung.", ""]

    out += ["## Z-B-Bau — Bau-Berichte gegen Hüllen `anlass=bau`", ""]
    if d["bau"] is None:
        out += ["%s: %s" % (NICHT_MESSBAR, d["huellen_fehler"] or d["bau_fehler"]), ""]
    else:
        out += ["Bau-Berichte im Fenster: %d · zugeordnet: %d · ohne Hülle: %d (Toleranz %.1f s)" % (
            len(d["bau_berichte"]), d["bau"]["zugeordnet"], len(d["bau"]["ohne_huelle"]), BAU_TOLERANZ_S), ""]
        out += _tabelle(["Welle", "Set", "Zeit", "Modell"], [
            (e["welle"], e["set_id"], _iso(e["ts"]), e["model"]) for e in d["bau"]["ohne_huelle"]])

    out += ["## E4 — Graph-Läufe (je Lauf, nicht je Spur)", ""]
    gl, gg = d["graph_lokal"], d["graph_langfuse"]
    if "fehler" in gl:
        out += ["Checkpoints: %s: %s" % (NICHT_MESSBAR, gl["fehler"]), ""]
    else:
        out += ["Lauf-Starts laut Checkpoints (%d Datei(en)): %d" % (gl["dateien"], sum(gl["zaehler"].values())),
                "Hinweis: Wiederaufnahmen (`--fortsetzen`) sind in den Checkpoints evtl. nicht von Neustarts zu trennen.", ""]
    if "fehler" in gg:
        out += ["Langfuse-Wurzeln: %s: %s" % (NICHT_MESSBAR, gg["fehler"]), ""]
    else:
        if gg.get("ruhig"):
            out += ["Keine Graph-Läufe im Fenster (lokal 0 Lauf-Starts und Langfuse 0 Wurzeln, beide Quellen antworteten).", ""]
        else:
            out += ["Wurzeln `LangGraph` in Langfuse: %d · davon ohne `lauf_ende`: %d%s" % (
                len(gg["wurzeln"]), len(gg["ohne_ende"]), " (abgeschnitten)" if gg.get("abgeschnitten") else ""), ""]
            out += _tabelle(["Welle", "Set", "Start", "Erklärung"],
                            [(w["welle"], w["set_id"], w["start_time"], e) for w, e in d["graph_erklaerungen"]["ohne_ende"]])
    if _graph_nm(d) is None and not gg.get("ruhig"):
        wurzeln = graph_wurzeln_zuordnen(gl["zaehler"], gg["wurzeln"])[0]
        ohne_lokal = sum(n for kk, n in wurzeln.items() if kk not in gl["zaehler"])
        out += ["Checkpoint-Läufe ohne Wurzel in Langfuse (Beispiel 3, Ziel: keine): %d · davon unerklärt: %d · "
                "Langfuse-Wurzeln ohne lokalen Checkpoint (Tests/andere Ordner, keine Abweichung): %d" % (
                    d["graph_fehlt"], d["graph_unerklaert"], ohne_lokal), ""]
        out += _tabelle(["Set", "Welle", "Checkpoint-Läufe", "Langfuse-Wurzeln", "Erklärung"],
                        [(s_ or "?", w_, n, wn, e) for s_, w_, n, wn, e in d["graph_erklaerungen"]["fehlt"]])
        if d.get("graph_mehrdeutig"):
            out += ["**Mehrdeutig (nicht zugeordnet, weder gefunden noch als Verlust je Ticket gezählt):** mehrere Tickets "
                    "derselben Welle haben Läufe ohne passende Wurzel, die Wurzeln tragen keine Ticket-Kennung (`unbekannt`).", ""]
            out += _tabelle(["Welle", "Beteiligte Kennungen", "Wurzeln ohne Kennung", "Summe Fehlbestand"],
                            [(m["welle"], ", ".join(m["kennungen"]), m["wurzeln"], m["fehlbestand"]) for m in d["graph_mehrdeutig"]])

    out += ["## Beispiel-1-Werte", ""]
    ch = d["clickhouse"]
    out += _tabelle(["Wert", "Messung", "Quelle"], [
        ("RAM-Obergrenze vmmemWSL (Spitze im Fenster)", d["ram"], "Prometheus `windows_process_working_set_private_bytes`"),
        ("ClickHouse-RAM, Spitze im Fenster (MemoryResident, Byte)", ch.get("ram_spitze"), "ClickHouse `system.asynchronous_metric_log`"),
        ("ClickHouse-RAM, Spitze im Fenster (MemoryTracking, Byte)", ch.get("ram_tracking_spitze"), "ClickHouse `system.metric_log`"),
        ("ClickHouse-Platz (Byte, aktive Teile)", ch.get("platte_bytes"), "ClickHouse `system.parts`"),
        ("Zeilen in events_core", ch.get("zeilen_events"), "ClickHouse `events_core FINAL`")])
    out += ["### Platten-Zuwachs (ClickHouse und MinIO, gegen `--start-stand`)", ""]
    out += _tabelle(["Wert", "Stand (Byte)", "Zuwachs", "Quelle"], d["platten_zuwachs"])
    if d["huellen_fehler"]:
        out += ["Aktive Sets je Stunde: %s: %s" % (NICHT_MESSBAR, d["huellen_fehler"]), ""]
    elif not d["sets_stunde"]:
        out += ["Aktive Sets je Stunde: %s: keine Hüllen mit `set_id` im Fenster (Quelle leer)." % NICHT_MESSBAR, ""]
    else:
        werte = list(d["sets_stunde"].values())
        out += ["Aktive Sets je Stunde (verschiedene `set_id` an Hüllen, UTC): Maximum %s, %d Stunden mit Aktivität." % (
            max(werte), len(werte)), ""]
        out += _tabelle(["Stunde", "Sets"], list(d["sets_stunde"].items()))

    out += ["## K108-Check (keine Auswahl im Langfuse-Zweig ausser der benannten Ausnahme)", "", d["k108"], ""]
    return "\n".join(out)


def schreibe_bericht(text: str, bis: datetime, ordner: Path | None = None) -> Path:
    ordner = ordner or _RUNTIME_DIR
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / ("langfuse_verlust_bericht_%s.md" % bis.strftime("%Y-%m-%d"))
    if pfad.exists():
        pfad = ordner / ("langfuse_verlust_bericht_%s.md" % bis.strftime("%Y-%m-%dT%H%M%S"))
    pfad.write_text(text, encoding="utf-8")
    return pfad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Langfuse-Verlust-Bericht (nur lesend)")
    ap.add_argument("--von", help="Fenster-Beginn (ISO, UTC wenn ohne Zone); Standard: Ende minus 24 h")
    ap.add_argument("--bis", help="Fenster-Ende (ISO); Standard: jetzt")
    ap.add_argument("--start-stand", help="JSON-Datei fuer den Platten-Zuwachs (wird beim ersten Lauf angelegt)")
    ap.add_argument("--ausgabe-ordner", help="Zielordner des Berichts (Standard _runtime)")
    ap.add_argument("--bau-toleranz-messen", action="store_true",
                    help="nur die Abstaende Bau-Bericht <-> Huelle ausgeben (Messung fuer BAU_TOLERANZ_S)")
    a = ap.parse_args(argv)
    bis = parse_zeit(a.bis) if a.bis else datetime.now(timezone.utc)
    von = parse_zeit(a.von) if a.von else bis - timedelta(hours=24)
    if von >= bis:
        print("--von muss vor --bis liegen", file=sys.stderr)
        return 2
    if a.bau_toleranz_messen:
        wts = worktrees()
        huellen, _abg = huellen_lesen(von, bis)
        ds = bau_abstaende(bau_berichte_lesen(wts, von, bis), huellen)
        if not ds:
            print("keine Bau-Berichte mit Huelle im Fenster")
            return 0
        q = lambda p: ds[min(len(ds) - 1, int(p * len(ds)))]  # noqa: E731
        print("n=%d min=%.2f median=%.2f p95=%.2f p99=%.2f max=%.2f (Sekunden)" % (
            len(ds), ds[0], q(0.5), q(0.95), q(0.99), ds[-1]))
        return 0
    d = sammle(von, bis, Path(a.start_stand) if a.start_stand else None)
    pfad = schreibe_bericht(bericht_text(d), bis, Path(a.ausgabe_ordner) if a.ausgabe_ordner else None)
    print(pfad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
